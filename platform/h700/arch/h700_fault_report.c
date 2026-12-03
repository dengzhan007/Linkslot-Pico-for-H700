/*
 * See h700_fault_report.h.
 */
#include "h700_fault_report.h"

static enum h700_fault_class h700_fault_class_for_status(uint32_t fs)
{
    switch (fs) {
    case 0x01u:
        return H700_FAULT_ALIGNMENT;
    case 0x03u:
        return H700_FAULT_ACCESS_FLAG_SECTION;
    case 0x05u:
        return H700_FAULT_TRANSLATION_SECTION;
    case 0x06u:
        return H700_FAULT_ACCESS_FLAG_PAGE;
    case 0x07u:
        return H700_FAULT_TRANSLATION_PAGE;
    case 0x08u:
        return H700_FAULT_EXTERNAL_ABORT;
    case 0x09u:
        return H700_FAULT_DOMAIN_SECTION;
    case 0x0Bu:
        return H700_FAULT_DOMAIN_PAGE;
    case 0x0Cu:
        return H700_FAULT_EXTERNAL_ABORT_WALK_L1;
    case 0x0Du:
        return H700_FAULT_PERMISSION_SECTION;
    case 0x0Eu:
        return H700_FAULT_EXTERNAL_ABORT_WALK_L2;
    case 0x0Fu:
        return H700_FAULT_PERMISSION_PAGE;
    case 0x19u:
        return H700_FAULT_PARITY;
    case 0x1Cu:
        return H700_FAULT_PARITY_WALK_L1;
    case 0x1Eu:
        return H700_FAULT_PARITY_WALK_L2;
    default:
        return H700_FAULT_UNKNOWN;
    }
}

int h700_fault_classify_data(uint32_t dfsr, struct h700_fault_info *info)
{
    uint32_t fs;

    if (info == 0)
        return -1;
    /* DFSR.FS is split across bit 10 and bits [3:0]. */
    fs = ((dfsr >> 6) & 0x10u) | (dfsr & 0x0Fu);
    info->fs = fs;
    info->cls = h700_fault_class_for_status(fs);
    info->write = (dfsr & H700_FAULT_DFSR_WNR) != 0u;
    info->lpae = (dfsr & H700_FAULT_DFSR_LPAE) != 0u;
    return 0;
}

const char *h700_fault_class_name(enum h700_fault_class cls)
{
    switch (cls) {
    case H700_FAULT_ALIGNMENT:
        return "alignment";
    case H700_FAULT_ACCESS_FLAG_SECTION:
        return "access-flag-section";
    case H700_FAULT_TRANSLATION_SECTION:
        return "translation-section";
    case H700_FAULT_ACCESS_FLAG_PAGE:
        return "access-flag-page";
    case H700_FAULT_TRANSLATION_PAGE:
        return "translation-page";
    case H700_FAULT_EXTERNAL_ABORT:
        return "external-abort";
    case H700_FAULT_DOMAIN_SECTION:
        return "domain-section";
    case H700_FAULT_DOMAIN_PAGE:
        return "domain-page";
    case H700_FAULT_EXTERNAL_ABORT_WALK_L1:
        return "external-abort-walk-l1";
    case H700_FAULT_PERMISSION_SECTION:
        return "permission-section";
    case H700_FAULT_EXTERNAL_ABORT_WALK_L2:
        return "external-abort-walk-l2";
    case H700_FAULT_PERMISSION_PAGE:
        return "permission-page";
    case H700_FAULT_PARITY:
        return "parity";
    case H700_FAULT_PARITY_WALK_L1:
        return "parity-walk-l1";
    case H700_FAULT_PARITY_WALK_L2:
        return "parity-walk-l2";
    case H700_FAULT_UNKNOWN:
        break;
    }
    return "unknown";
}