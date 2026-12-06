/* Minimal read-only FAT16/FAT32 reader - see fat_ro.h. exFAT volumes are handed to fat_exfat.c. */
#include "fat_ro.h"
#include "fat_exfat.h"

/* Diagnostic only: the last check that refused a mount, 0 when accepted.
 * Declared before parse_bpb(), which sets it at every checkpoint. */
int fat_ro_last_reject;
/* Diagnostic only: how many try_vbr attempts ran for the last mount. */
int fat_ro_mount_attempts;
/* Diagnostic only: the values parse_bpb actually used for the cluster count. */
unsigned fat_ro_trace_total, fat_ro_trace_first, fat_ro_trace_spc, fat_ro_trace_clus;
/* Diagnostic only: why fat_open refused the path (0 ok, -2 opendir, -3 not found). */
int fat_ro_open_rc;
/* Diagnostic only: how far the raw directory walker got. */
unsigned fat_ro_raw_calls, fat_ro_raw_rc, fat_ro_raw_b0;
unsigned fat_ro_dir_cluster, fat_ro_dir_root_left, fat_ro_dir_total_clus;
unsigned fat_ro_probe_mounted, fat_ro_probe_exfat, fat_ro_probe_first_clus;
/* Diagnostic only: sector reads attempted by the FAT layer and the last failure. */
unsigned fat_ro_read_calls, fat_ro_read_fails, fat_ro_read_last_lba;

/* Diagnostic entry point: walk one raw record without going through
 * fat_readdir, so a fault in that wrapper cannot hide the walker's behaviour. */
static void dir_init(fat_vol *v, fat_dir *d, uint32_t first_clus);
static int next_raw(fat_dir *d, uint8_t out[32]);

int fat_ro_probe_next(fat_vol *v, unsigned *out_b0, unsigned *out_rc)
{
	fat_dir d;
	uint8_t rec[32];
	int r;

	if (v == 0)
		return -1;
	dir_init(v, &d, v->is_fat32 ? v->root_cluster : 0);
	fat_ro_probe_mounted = v->mounted;
	fat_ro_probe_exfat = v->is_exfat;
	fat_ro_probe_first_clus = d.cluster;
	r = next_raw(&d, rec);
	*out_b0 = r ? rec[0] : 0u;
	*out_rc = r ? 1u : 0u;
	return r;
}

/* ---- tiny mem helpers (no libc dependency in LK) ---- */static void fr_memcpy(void *d, const void *s, unsigned n)
{ unsigned char *dp = d; const unsigned char *sp = s; while (n--) *dp++ = *sp++; }

static uint16_t rd16(const uint8_t *p) { return (uint16_t)(p[0] | (p[1] << 8)); }
static uint32_t rd32(const uint8_t *p)
{ return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24); }

/* read one 512B sector into the caller's buffer: each reader has its own, so threads reading the
 * card at once (the menu, the card writer, the settings writer, fastboot) never share one */
static int read_sec(fat_vol *v, uint32_t lba, uint8_t *buf)
{
	++fat_ro_read_calls;
	if (v->rd(v->ctx, lba, 1, buf) == 1) return 0;
	++fat_ro_read_fails;
	fat_ro_read_last_lba = lba;
	return -1;
}

/* absolute LBA of data cluster N (>=2) */
static uint32_t clus_lba(fat_vol *v, uint32_t n)
{ return v->data_start + (n - 2) * v->sec_per_clus; }

/* next cluster in the chain, or 0 on end-of-chain / error */
__attribute__((weak)) void h700_fat_read_exit_probe(uint32_t got, uint32_t len,
                                                    uint32_t clus, uint32_t inclus,
                                                    uint32_t cbytes, uint32_t reason)
{
	(void)got; (void)len; (void)clus; (void)inclus; (void)cbytes; (void)reason;
}

static uint32_t fat_read_stop(uint32_t got, uint32_t len, uint32_t clus,
                              uint32_t inclus, uint32_t cbytes, uint32_t reason)
{
	h700_fat_read_exit_probe(got, len, clus, inclus, cbytes, reason);
	return got;
}
__attribute__((weak)) void h700_fat_chain_probe(uint32_t clus, uint32_t next)
{
	(void)clus;
	(void)next;
}
static uint32_t next_cluster(fat_vol *v, uint32_t n)
{
	uint32_t byteoff = v->is_fat32 ? n * 4u : n * 2u;
	uint32_t sec = v->fat_start + byteoff / 512u;
	uint32_t off = byteoff % 512u;
	uint32_t val;
	uint8_t fatb[512];
	if (v->rd(v->ctx, sec, 1, fatb) != 1) return 0;
	if (v->is_fat32) {
		val = rd32(fatb + off) & 0x0FFFFFFFu;
		return (val >= 0x0FFFFFF8u) ? 0 : val;
	}
	val = rd16(fatb + off);
	return (val >= 0xFFF8u) ? 0 : val;
}

static int parse_bpb(fat_vol *v, const uint8_t *b,
                     uint32_t part_lba, uint32_t partition_sectors)
{
	uint16_t bps = rd16(b + 0x0B);
	uint8_t spc = b[0x0D];
	uint16_t reserved = rd16(b + 0x0E);
	uint8_t nfats = b[0x10];
	uint16_t root_ents = rd16(b + 0x11);
	uint32_t tot16 = rd16(b + 0x13), tot32 = rd32(b + 0x20);
	uint16_t fatsz16 = rd16(b + 0x16);
	uint32_t fatsz = fatsz16;
	uint32_t total, dataclus, root_cluster = 0;
	uint64_t root_dir_secs, first_data, fat_entries;
	int fat32 = (fatsz16 == 0);

	fat_ro_last_reject = 11;
	if (bps != 512u || spc == 0u || (spc & (spc - 1u)) != 0u ||
	    reserved == 0u || nfats == 0u || nfats > 2u)
		return -1;

	fat_ro_last_reject = 12;
	if (fat32) {
		fatsz = rd32(b + 0x24);
		if (root_ents != 0u)
			return -1;
	} else if (root_ents == 0u) {
		return -1;
	}

	fat_ro_last_reject = 13;
	total = tot16 ? tot16 : tot32;
	if (total == 0u || fatsz == 0u)
		return -1;
	if (partition_sectors != 0u && total > partition_sectors)
		return -1;
	if ((uint64_t)part_lba + total - 1u > 0xffffffffull)
		return -1;

	fat_ro_last_reject = 14;
	root_dir_secs = ((uint64_t)root_ents * 32u + (bps - 1u)) / bps;
	first_data = (uint64_t)reserved + (uint64_t)nfats * fatsz + root_dir_secs;
	if (first_data >= total || first_data > 0xffffffffull)
		return -1;

	fat_ro_last_reject = 15;
	dataclus = (uint32_t)(((uint64_t)total - first_data) / spc);
	fat_ro_trace_total = total;
	fat_ro_trace_first = (unsigned)first_data;
	fat_ro_trace_spc = spc;
	fat_ro_trace_clus = dataclus;
	if (dataclus == 0u) {
		fat_ro_last_reject = 151;   /* total <= first_data, or spc larger than the volume */
		return -1;
	}
	if (!fat32 && (dataclus < 4085u || dataclus >= 65525u)) {
		fat_ro_last_reject = 152;   /* FAT12 and FAT32-shaped FAT16 layouts are unsupported. */
		return -1;
	}
	if (fat32 && (dataclus < 4085u || dataclus > 0x0FFFFFF5u)) {
		fat_ro_last_reject = 153;   /* FAT32 cluster count outside the representable range */
		return -1;
	}

	fat_ro_last_reject = 16;
	fat_entries = ((uint64_t)fatsz * 512u) / (fat32 ? 4u : 2u);
	if (fat_entries < (uint64_t)dataclus + 2u)
		return -1;

	fat_ro_last_reject = 17;
	if (fat32) {
		root_cluster = rd32(b + 0x2C);
		if (root_cluster < 2u || (uint64_t)root_cluster >= (uint64_t)dataclus + 2u)
			return -1;
	}

	v->bytes_per_sec = bps;
	v->sec_per_clus = spc;
	v->num_fats = nfats;
	v->part_lba = part_lba;
	v->partition_sectors = partition_sectors;
	v->volume_sectors = total;
	v->fat_start = part_lba + reserved;
	v->fat_sectors = fatsz;
	v->data_start = part_lba + (uint32_t)first_data;
	v->total_clusters = dataclus;
	v->is_fat32 = (uint8_t)fat32;

	if (fat32) {
		v->root_cluster = root_cluster;
		v->root_start = 0u;
		v->root_sectors = 0u;
	} else {
		v->root_cluster = 0u;
		v->root_start = part_lba + reserved + (uint32_t)nfats * fatsz;
		v->root_sectors = (uint32_t)root_dir_secs;
	}
	fat_ro_last_reject = 0;
	return 0;
}

void fat_set_writer(fat_vol *v, fat_write_fn wr) { v->wr = wr; }

/* "EXFAT   " (8 bytes at VBR offset 3) marks an exFAT volume - which SDXC cards
 * ship with by default and this reader does not support. Detect it so the caller
 * can tell the user to reformat FAT32 instead of failing with a generic error. */
static int is_exfat_vbr(const uint8_t *s)
{
	static const char sig[8] = { 'E','X','F','A','T',' ',' ',' ' };
	int i;
	for (i = 0; i < 8; i++) if (s[3 + i] != (uint8_t)sig[i]) return 0;
	return 1;
}

/* ---- volume probing: bare VBR, MBR, GPT, and a fallback scan for a damaged table ---- */

/* Try a volume boot record at `lba`: FAT16/32 (BPB) or exFAT. 0 when mounted. */
static int s_saw_bad_exfat;   /* an exFAT boot sector was found but its volume did not mount */
static int try_vbr(fat_vol *v, fat_read_fn rd, void *ctx,
                   uint32_t lba, uint32_t partition_sectors)
{
	uint8_t vbr[512];

	fat_ro_last_reject = 1;
	++fat_ro_mount_attempts;
	if (partition_sectors != 0u &&
	    (uint64_t)lba + partition_sectors - 1u > 0xffffffffull)
		return -1;
	fat_ro_last_reject = 2;
	if (rd(ctx, lba, 1, vbr) != 1) return -1;
	fat_ro_last_reject = 3;
	if (vbr[510] != 0x55 || vbr[511] != 0xAA) return -1;
	fat_ro_last_reject = 4;
	if (is_exfat_vbr(vbr)) {
		if (exfat_mount(v, lba, vbr, partition_sectors) == 0) return 0;
		s_saw_bad_exfat = 1;
		return -4;
	}
	fat_ro_last_reject = 5;
	if ((vbr[0] == 0xEB || vbr[0] == 0xE9) &&
	    parse_bpb(v, vbr, lba, partition_sectors) == 0)
		return 0;
	return -1;
}

/* CRC32 (IEEE, reflected) for the GPT header and entry array checks */
static uint32_t crc32_buf(uint32_t crc, const uint8_t *p, uint32_t n)
{
	crc = ~crc;
	while (n--) {
		int k;
		crc ^= *p++;
		for (k = 0; k < 8; k++) crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
	}
	return ~crc;
}

/* Walk a GPT whose header sits at `hdr_lba` (1 for the primary, the alternate LBA for the
 * backup). Every number is range checked and both CRCs verified before any entry is used.
 * Returns 0 when a FAT or exFAT volume mounted, -1 when the header is unusable, -3 when it
 * is sound but holds no readable volume. */
static int try_gpt(fat_vol *v, fat_read_fn rd, void *ctx, uint32_t hdr_lba, uint32_t *alt_lba)
{
	static const char sig[8] = { 'E','F','I',' ','P','A','R','T' };
	uint8_t h[512];
	uint32_t hsize, hcrc, calc, ent_lba, nent, esz, acrc, i, got_any = 0;
	if (alt_lba) *alt_lba = 0;
	if (rd(ctx, hdr_lba, 1, h) != 1) return -1;
	for (i = 0; i < 8; i++) if (h[i] != (uint8_t)sig[i]) return -1;
	hsize = rd32(h + 12);
	if (hsize < 92 || hsize > 512) return -1;
	hcrc = rd32(h + 16);
	h[16] = h[17] = h[18] = h[19] = 0;
	calc = crc32_buf(0, h, hsize);
	if (calc != hcrc) return -1;
	if (rd32(h + 24) != hdr_lba || rd32(h + 28) != 0) return -1;      /* MyLBA must match where we read it */
	if (alt_lba) *alt_lba = rd32(h + 32) ? (rd32(h + 36) ? 0u : rd32(h + 32)) : 0u;
	ent_lba = rd32(h + 72);
	if (rd32(h + 76) != 0 || ent_lba < 2u) return -1;
	nent = rd32(h + 80); esz = rd32(h + 84); acrc = rd32(h + 88);
	if (esz < 128 || esz > 512 || (esz & (esz - 1u)) || nent == 0 || nent > 128u) return -1;
	/* the entry array CRC covers nent * esz bytes: read the whole bounded array (<= 16 KB) */
	{
		static uint8_t arr[128 * 128];
		uint32_t total = nent * esz, lba = ent_lba, off = 0;
		if (total > sizeof arr) return -1;
		while (off < total) {
			if (rd(ctx, lba, 1, arr + off) != 1) return -1;
			off += 512u; lba++;
		}
		if (crc32_buf(0, arr, total) != acrc) return -1;
		for (i = 0; i < nent; i++) {
			const uint8_t *pe = arr + i * esz;
			uint32_t first = rd32(pe + 32), first_hi = rd32(pe + 36), last = rd32(pe + 40), last_hi = rd32(pe + 44);
			int zero = 1, k;
			for (k = 0; k < 16; k++) if (pe[k]) { zero = 0; break; }
			if (zero) continue;                                   /* unused slot */
			uint64_t part_size;
			if (first_hi || last_hi || first < 2u || last < first) continue;
			part_size = (uint64_t)last - first + 1u;
			if (part_size == 0u || part_size > 0xffffffffull) continue;
			got_any = 1;
			if (try_vbr(v, rd, ctx, first, (uint32_t)part_size) == 0) return 0;
		}
	}
	return got_any ? -3 : -2;
}

int fat_mount(fat_vol *v, fat_read_fn rd, void *ctx)
{
	uint8_t s0[512];
	int i, r, saw_protective = 0;
	if (!v || !rd) return -1;
	v->wr = 0;
	v->rd = rd; v->ctx = ctx; v->mounted = 0; v->is_exfat = 0; v->is_fat32 = 0;
	v->partition_sectors = 0u; v->volume_sectors = 0u;
	v->fatw_valid = 0; v->fatw_dirty = 0;   /* drop any stale write-back FAT cache */
	s_saw_bad_exfat = 0;
	if (rd(ctx, 0, 1, s0) != 1) return -1;
	/* 1. bare volume ("superfloppy"): the first sector is itself a VBR */
	if (s0[510] == 0x55 && s0[511] == 0xAA) {
		if (is_exfat_vbr(s0)) { if (exfat_mount(v, 0, s0, 0u) == 0) { v->mounted = 1; return 0; } return -4; }
		if ((s0[0] == 0xEB || s0[0] == 0xE9) && parse_bpb(v, s0, 0, 0u) == 0) { v->mounted = 1; return 0; }
		/* 2. MBR partition table: every entry is range checked; a protective entry (0xEE)
		 * or an empty table sends us to the GPT */
		for (i = 0; i < 4; i++) {
			const uint8_t *e = s0 + 0x1BE + i * 16;
			uint8_t type = e[4];
			uint32_t lba = rd32(e + 8), cnt = rd32(e + 12);
			if (type == 0xEE) { saw_protective = 1; continue; }
			if (type == 0 || lba < 1u || cnt == 0u ||
			    (uint64_t)lba + cnt - 1u > 0xffffffffull) continue;
			/* FAT16 0x04/0x06/0x0E, FAT32 0x0B/0x0C, exFAT/NTFS 0x07: but the type byte is
			 * advisory (formatters leave it stale), so any entry gets its VBR looked at */
			if (try_vbr(v, rd, ctx, lba, cnt) == 0) { v->mounted = 1; return 0; }
		}
	} else {
		saw_protective = 1;   /* no MBR signature: still look for a GPT, then the raw scan */
	}
	/* 3. GPT: the primary header at LBA 1, then the backup named by it (a damaged primary
	 * is exactly what the backup is for) */
	{
		uint32_t alt = 0;
		r = try_gpt(v, rd, ctx, 1u, &alt);
		if (r == 0) { v->mounted = 1; return 0; }
		if (r == -1 && alt && alt != 1u) {
			r = try_gpt(v, rd, ctx, alt, 0);
			if (r == 0) { v->mounted = 1; return 0; }
		}
	}
	(void)saw_protective;
	/* 4. damaged or missing table: probe the alignments formatters use for the first
	 * partition (1 MB, 4 MB, 8 MB, 16 MB; the legacy 63 sectors; 32 KB) */
	{
		static const uint32_t probe[] = { 2048u, 8192u, 16384u, 32768u, 63u, 64u, 128u, 256u, 65536u, 4096u };
		for (i = 0; i < (int)(sizeof probe / sizeof probe[0]); i++)
			if (try_vbr(v, rd, ctx, probe[i], 0u) == 0) { v->mounted = 1; return 0; }
	}
	return s_saw_bad_exfat ? -4 : -3;   /* -4: an exFAT volume is there but unreadable (damaged) */
}

/* Mount a known partition without probing unrelated LBAs. */
int fat_mount_partition(fat_vol *v, fat_read_fn rd, void *ctx,
                        uint32_t part_lba, uint32_t partition_sectors)
{
	int result;
	if (!v || !rd || partition_sectors == 0u ||
	    (uint64_t)part_lba + partition_sectors - 1u > 0xffffffffull)
		return -1;

	v->wr = 0;
	v->rd = rd;
	v->ctx = ctx;
	v->mounted = 0;
	v->is_exfat = 0;
	v->is_fat32 = 0;
	v->partition_sectors = partition_sectors;
	v->volume_sectors = 0u;
	v->fatw_valid = 0;
	v->fatw_dirty = 0;
	s_saw_bad_exfat = 0;

	result = try_vbr(v, rd, ctx, part_lba, partition_sectors);
	if (result == 0) v->mounted = 1;
	return result;
}

/* ---- directory iteration ---- */
static void dir_init(fat_vol *v, fat_dir *d, uint32_t first_clus)
{
	d->v = v; d->end = 0; d->hops = 0;
	d->ent_in_sec = 0; d->sec_in_clus = 0;
	if (first_clus == 0 && !v->is_fat32) {            /* FAT16 fixed root */
		d->cluster = 0;
		d->root_sec = v->root_start; d->root_left = v->root_sectors;
	} else {
		d->cluster = first_clus ? first_clus : v->root_cluster;
		d->root_sec = 0; d->root_left = 0;
	}
}

/* fetch the next raw 32-byte directory record into out[]; 0 at end */
static int next_raw(fat_dir *d, uint8_t out[32])
{
	fat_vol *v = d->v;
	/* One sector of scratch. It used to live on the stack, where the shim's
	 * 8 KiB budget could not hold fat_open -> fat_readdir -> next_raw; the
	 * overflow landed in .bss and corrupted the volume. Directory iteration is
	 * serialised per volume, so a file-scope buffer is safe here. */
	static uint8_t sb[512];

	++fat_ro_raw_calls;
	fat_ro_dir_cluster = d->cluster;
	fat_ro_dir_root_left = d->root_left;
	fat_ro_dir_total_clus = v->total_clusters;
	for (;;) {
		uint32_t lba;
		if (d->end) return 0;
		if (d->cluster == 0) {                    /* FAT16 root */
			if (d->root_left == 0) { d->end = 1; return 0; }
			lba = d->root_sec;
		} else {
			if (d->cluster < 2 || d->cluster >= v->total_clusters + 2) { d->end = 1; return 0; }
			lba = clus_lba(v, d->cluster) + d->sec_in_clus;
		}
		if (read_sec(v, lba, sb) != 0) { d->end = 1; return 0; }
		{
			uint8_t *rec = sb + d->ent_in_sec * 32;
			d->ent_in_sec++;
			if (d->ent_in_sec >= 16) {        /* advance to next sector */
				d->ent_in_sec = 0;
				if (d->cluster == 0) { d->root_sec++; d->root_left--; }
				else {
					d->sec_in_clus++;
					if (d->sec_in_clus >= v->sec_per_clus) {
						d->sec_in_clus = 0;
						d->cluster = next_cluster(v, d->cluster);
						if (d->cluster == 0 || ++d->hops > v->total_clusters) d->end = 1;
					}
				}
			}
			if (rec[0] == 0x00) { d->end = 1; return 0; }   /* end of dir */
			fat_ro_raw_b0 = rec[0];
			fat_ro_raw_rc = 1;
			fr_memcpy(out, rec, 32);
			return 1;
		}
	}
}

/* the 13 UTF-16 units of one LFN record, as they are (the padding after the name's end, 0xFFFF,
 * read as 0) */
static void lfn_chunk(const uint8_t *rec, uint16_t *dst)
{
	static const int off[13] = { 1,3,5,7,9, 14,16,18,20,22,24, 28,30 };
	int i;
	for (i = 0; i < 13; i++) {
		uint16_t u = rd16(rec + off[i]);
		dst[i] = u == 0xFFFF ? 0 : u;
	}
}

int fat_opendir(fat_vol *v, const char *path, fat_dir *d)
{
	fat_dir cur;
	const char *p = path;
	if (!v->mounted) return -1;
	if (v->is_exfat) return exfat_opendir(v, path, d);
	dir_init(v, &cur, v->is_fat32 ? v->root_cluster : 0);
	while (*p == '/') p++;
	while (*p) {                                      /* walk each component */
		char comp[256]; int n = 0;
		fat_dirent e; int found = 0;
		while (*p && *p != '/' && n < 255) comp[n++] = *p++;
		comp[n] = 0;
		while (*p == '/') p++;
		if (n == 0) break;
		while (fat_readdir(&cur, &e)) {
			if (e.is_dir && fat_name_eq(comp, e.name)) {
				dir_init(v, &cur, e.first_clus); found = 1; break;
			}
		}
		if (!found) return -2;
	}
	*d = cur;
	return 0;
}

/* open the directory a listing entry names (the right one of two with the same name) */
int fat_opendir_entry(fat_vol *v, const fat_dirent *e, fat_dir *d)
{
	if (!v->mounted || !e->is_dir) return -1;
	if (v->is_exfat) exfat_dir_at(v, d, e);
	else dir_init(v, d, e->first_clus);
	return 0;
}

int fat_readdir(fat_dir *d, fat_dirent *e)
{
	uint8_t rec[32];
	uint16_t lfn[261];                             /* the long name's UTF-16 units, 0 after its end */
	int have_lfn = 0, i;
	if (d->v && d->v->is_exfat) return exfat_readdir(d, e);
	lfn[0] = 0;
	while (next_raw(d, rec)) {
		uint8_t attr = rec[11];
		if (rec[0] == 0xE5) { have_lfn = 0; lfn[0] = 0; continue; }   /* deleted */
		if (attr == 0x0F) {                            /* LFN record */
			int seq = (rec[0] & 0x1F);
			if (seq >= 1 && seq <= 20) {
				lfn_chunk(rec, lfn + (seq - 1) * 13);
				if ((seq - 1) * 13 + 13 > have_lfn) have_lfn = (seq - 1) * 13 + 13;
				lfn[have_lfn] = 0;
			}
			continue;
		}
		if (attr & 0x08) { have_lfn = 0; lfn[0] = 0; continue; }      /* volume label */
		/* short entry: build the name */
		if (have_lfn && lfn[0]) {
			fat_u16_name(lfn, have_lfn, e->name, 256);
		} else {
			char nm[13]; int k = 0;
			for (i = 0; i < 8 && rec[i] != ' '; i++) nm[k++] = rec[i];
			if (rec[8] != ' ') {
				nm[k++] = '.';
				for (i = 8; i < 11 && rec[i] != ' '; i++) nm[k++] = rec[i];
			}
			nm[k] = 0;
			for (i = 0; i <= k; i++) e->name[i] = nm[i];
		}
		e->is_dir = (attr & 0x10) ? 1 : 0;
		e->size = rd32(rec + 28);
		e->first_clus = ((uint32_t)rd16(rec + 20) << 16) | rd16(rec + 26);
		/* skip "." and ".." */
		if (e->name[0] == '.' && (e->name[1] == 0 || (e->name[1] == '.' && e->name[2] == 0))) {
			have_lfn = 0; lfn[0] = 0; continue;
		}
		return 1;
	}
	return 0;
}

int fat_open(fat_vol *v, const char *path, fat_file *f)
{
	const char *slash = 0, *p = path;
	char dirpath[64]; int dn;
	fat_dir d; fat_dirent e;
	if (!v->mounted) return -1;
	if (v->is_exfat) return exfat_open(v, path, f);
	for (; *p; p++) if (*p == '/') slash = p;         /* last slash */
	dn = slash ? (int)(slash - path) : 0;
	if (dn >= 64) return -1;
	for (p = path; p < path + dn; p++) dirpath[p - path] = *p;
	dirpath[dn] = 0;
	if (fat_opendir(v, dn ? dirpath : "/", &d) != 0) { fat_ro_open_rc = -2; return -2; }
	{
		const char *fname = slash ? slash + 1 : path;
		while (fat_readdir(&d, &e)) {
			if (!e.is_dir && fat_name_eq(fname, e.name)) {
				f->v = v; f->first_clus = e.first_clus; f->size = e.size; f->ex_nofat = 0;
				fat_ro_open_rc = 0;
				return 0;
			}
		}
	}
	fat_ro_open_rc = -3;
	return -3;
}

/* next_cluster with a caller-held one-sector FAT cache: a sequential chain walk
 * mostly hits the same FAT sector (128 FAT32 entries per sector), so this turns
 * thousands of FAT-sector reads into a handful. fatb/fatb_sec persist across
 * calls; *fatb_sec == 0xFFFFFFFF means empty. */
static uint32_t nextc_cached(fat_vol *v, uint32_t n, uint8_t *fatb, uint32_t *fatb_sec)
{
	uint32_t byteoff = v->is_fat32 ? n * 4u : n * 2u;
	uint32_t sec = v->fat_start + byteoff / 512u;
	uint32_t off = byteoff % 512u;
	uint32_t val;
	if (sec != *fatb_sec) {
		if (v->rd(v->ctx, sec, 1, fatb) != 1) return 0;
		*fatb_sec = sec;
	}
	if (v->is_fat32) { val = rd32(fatb + off) & 0x0FFFFFFFu; val = (val >= 0x0FFFFFF8u) ? 0 : val; h700_fat_chain_probe(n, val); return val; }
	val = rd16(fatb + off);
	val = (val >= 0xFFF8u) ? 0 : val;
	h700_fat_chain_probe(n, val);
	return val;
}

uint32_t fat_read(fat_file *f, uint32_t off, void *buf, uint32_t len)
{
	fat_vol *v = f->v;
	if (v->is_exfat) return exfat_read(f, off, buf, len);
	uint32_t cbytes = (uint32_t)v->sec_per_clus * 512u;
	uint32_t got = 0, clus = f->first_clus, skip, i;
	uint8_t *out = buf;
	uint8_t fatb[512]; uint32_t fatb_sec = 0xFFFFFFFFu;   /* local FAT-sector cache */
	uint32_t inclus;
	if (off >= f->size) return 0;
	if (off + len > f->size) len = f->size - off;
	skip = off / cbytes;                              /* clusters to skip */
	for (i = 0; i < skip && clus; i++) clus = nextc_cached(v, clus, fatb, &fatb_sec);
	if (!clus) return 0;
	inclus = off % cbytes;                            /* byte offset within cluster */
	while (len && clus >= 2) {
		/* Coalesce a run of physically CONTIGUOUS clusters (clus, clus+1, ...)
		 * into ONE big block transfer straight into the caller buffer. A ROM is
		 * usually contiguous, so a 16MB load becomes a couple of transfers
		 * instead of ~4096 (one per cluster) plus ~4096 FAT walks. Only when we
		 * are at a cluster boundary and want at least a whole cluster. */
		if (inclus == 0 && len >= cbytes) {
			uint32_t want_clus = len / cbytes;
			uint32_t c = clus, run = 1;
			uint32_t succ = nextc_cached(v, c, fatb, &fatb_sec);
			uint32_t nsec;
			while (run < want_clus && succ == c + 1u) {
				c = succ; run++;
				succ = nextc_cached(v, c, fatb, &fatb_sec);
			}
			nsec = run * (uint32_t)v->sec_per_clus;
			if (v->rd(v->ctx, clus_lba(v, clus), nsec, out + got) != nsec) return fat_read_stop(got, len, clus, inclus, cbytes, 1u);
			got += nsec * 512u; len -= nsec * 512u;
			clus = succ;                              /* successor of the last cluster in the run */
			continue;
		}
		/* Partial cluster (a non-zero head offset, or a final tail < one cluster):
		 * read whole sectors in bulk, bouncing through a sector of its own only for a partial
		 * head/tail sector. */
		{
			uint32_t sec = inclus / 512u, so = inclus % 512u;
			uint32_t lba = clus_lba(v, clus) + sec;
			while (sec < v->sec_per_clus && len) {
				if (so == 0 && len >= 512u) {
					uint32_t maxsec = v->sec_per_clus - sec;
					uint32_t wantsec = len / 512u;
					uint32_t nsec = wantsec < maxsec ? wantsec : maxsec;
					if (v->rd(v->ctx, lba, nsec, out + got) != nsec) return fat_read_stop(got, len, clus, inclus, cbytes, 2u);
					got += nsec * 512u; len -= nsec * 512u;
					sec += nsec; lba += nsec;
				} else {
					uint32_t n = 512u - so; if (n > len) n = len;
					uint8_t sb[512];
					if (read_sec(v, lba, sb) != 0) return fat_read_stop(got, len, clus, inclus, cbytes, 3u);
					fr_memcpy(out + got, sb + so, n);
					got += n; len -= n; so = 0; sec++; lba++;
				}
			}
			inclus = 0;
			if (len) clus = nextc_cached(v, clus, fatb, &fatb_sec);
		}
	}
	return fat_read_stop(got, len, clus, inclus, cbytes, 0u);
}
