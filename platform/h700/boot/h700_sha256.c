#include "h700_sha256.h"

static const uint32_t K[64] = {
    0x428a2f98u, 0x71374491u, 0xb5c0fbcfu, 0xe9b5dba5u, 0x3956c25bu, 0x59f111f1u,
    0x923f82a4u, 0xab1c5ed5u, 0xd807aa98u, 0x12835b01u, 0x243185beu, 0x550c7dc3u,
    0x72be5d74u, 0x80deb1feu, 0x9bdc06a7u, 0xc19bf174u, 0xe49b69c1u, 0xefbe4786u,
    0x0fc19dc6u, 0x240ca1ccu, 0x2de92c6fu, 0x4a7484aau, 0x5cb0a9dcu, 0x76f988dau,
    0x983e5152u, 0xa831c66du, 0xb00327c8u, 0xbf597fc7u, 0xc6e00bf3u, 0xd5a79147u,
    0x06ca6351u, 0x14292967u, 0x27b70a85u, 0x2e1b2138u, 0x4d2c6dfcu, 0x53380d13u,
    0x650a7354u, 0x766a0abbu, 0x81c2c92eu, 0x92722c85u, 0xa2bfe8a1u, 0xa81a664bu,
    0xc24b8b70u, 0xc76c51a3u, 0xd192e819u, 0xd6990624u, 0xf40e3585u, 0x106aa070u,
    0x19a4c116u, 0x1e376c08u, 0x2748774cu, 0x34b0bcb5u, 0x391c0cb3u, 0x4ed8aa4au,
    0x5b9cca4fu, 0x682e6ff3u, 0x748f82eeu, 0x78a5636fu, 0x84c87814u, 0x8cc70208u,
    0x90befffau, 0xa4506cebu, 0xbef9a3f7u, 0xc67178f2u
};

static uint32_t rotr(uint32_t value, unsigned bits)
{
    return (value >> bits) | (value << (32u - bits));
}

static void compress(uint32_t state[8], const uint8_t block[H700_SHA256_BLOCK_BYTES])
{
    uint32_t w[64];
    uint32_t a, b, c, d, e, f, g, h;
    unsigned index;

    for (index = 0u; index < 16u; ++index) {
        w[index] = ((uint32_t)block[index * 4u] << 24) |
                   ((uint32_t)block[index * 4u + 1u] << 16) |
                   ((uint32_t)block[index * 4u + 2u] << 8) |
                   (uint32_t)block[index * 4u + 3u];
    }
    for (index = 16u; index < 64u; ++index) {
        uint32_t s0 = rotr(w[index - 15u], 7u) ^ rotr(w[index - 15u], 18u) ^ (w[index - 15u] >> 3u);
        uint32_t s1 = rotr(w[index - 2u], 17u) ^ rotr(w[index - 2u], 19u) ^ (w[index - 2u] >> 10u);
        w[index] = w[index - 16u] + s0 + w[index - 7u] + s1;
    }

    a = state[0]; b = state[1]; c = state[2]; d = state[3];
    e = state[4]; f = state[5]; g = state[6]; h = state[7];

    for (index = 0u; index < 64u; ++index) {
        uint32_t s1 = rotr(e, 6u) ^ rotr(e, 11u) ^ rotr(e, 25u);
        uint32_t ch = (e & f) ^ ((~e) & g);
        uint32_t temp1 = h + s1 + ch + K[index] + w[index];
        uint32_t s0 = rotr(a, 2u) ^ rotr(a, 13u) ^ rotr(a, 22u);
        uint32_t maj = (a & b) ^ (a & c) ^ (b & c);
        uint32_t temp2 = s0 + maj;

        h = g; g = f; f = e; e = d + temp1;
        d = c; c = b; b = a; a = temp1 + temp2;
    }

    state[0] += a; state[1] += b; state[2] += c; state[3] += d;
    state[4] += e; state[5] += f; state[6] += g; state[7] += h;
}

void h700_sha256(const void *data, uint32_t length, uint8_t digest[H700_SHA256_DIGEST_BYTES])
{
    uint32_t state[8] = {
        0x6a09e667u, 0xbb67ae85u, 0x3c6ef372u, 0xa54ff53au,
        0x510e527fu, 0x9b05688cu, 0x1f83d9abu, 0x5be0cd19u
    };
    const uint8_t *bytes = (const uint8_t *)data;
    uint8_t block[H700_SHA256_BLOCK_BYTES];
    uint32_t offset = 0u;
    uint32_t index;
    uint64_t bit_length;

    while (length - offset >= H700_SHA256_BLOCK_BYTES) {
        compress(state, bytes + offset);
        offset += H700_SHA256_BLOCK_BYTES;
    }

    for (index = 0u; index < H700_SHA256_BLOCK_BYTES; ++index)
        block[index] = 0u;
    for (index = 0u; offset + index < length; ++index)
        block[index] = bytes[offset + index];
    block[index] = 0x80u;

    if (index >= 56u) {
        compress(state, block);
        for (index = 0u; index < H700_SHA256_BLOCK_BYTES; ++index)
            block[index] = 0u;
    }

    bit_length = (uint64_t)length * 8u;
    for (index = 0u; index < 8u; ++index)
        block[63u - index] = (uint8_t)(bit_length >> (index * 8u));
    compress(state, block);

    for (index = 0u; index < 8u; ++index) {
        digest[index * 4u + 0u] = (uint8_t)(state[index] >> 24);
        digest[index * 4u + 1u] = (uint8_t)(state[index] >> 16);
        digest[index * 4u + 2u] = (uint8_t)(state[index] >> 8);
        digest[index * 4u + 3u] = (uint8_t)state[index];
    }
}
