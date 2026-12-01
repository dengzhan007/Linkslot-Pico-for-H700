#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "h700_rg34xx_input_poller.h"

typedef struct mock_pio { uint32_t a,e,offsets[16]; size_t reads; } mock_pio_t;
static uint32_t read32(void *ctx,uint32_t off) {
    mock_pio_t *m=(mock_pio_t *)ctx;
    assert(m && m->reads<16u);
    m->offsets[m->reads++]=off;
    if(off==H700_RG34XX_PIO_PA_DATA_OFFSET) return m->a;
    if(off==H700_RG34XX_PIO_PE_DATA_OFFSET) return m->e;
    assert(0 && "unexpected PIO register");
    return 0u;
}
static h700_rg34xx_input_scan_io_v1_t io_for(mock_pio_t *m) {
    h700_rg34xx_input_scan_io_v1_t io={
        H700_RG34XX_INPUT_SCAN_ABI_VERSION,
        (uint32_t)sizeof(h700_rg34xx_input_scan_io_v1_t),m,read32
    };
    return io;
}
static void test_service_descriptor(void) {
    h700_input_queue_t q; h700_input_service_v1_t s={0}; h700_input_event_t e;
    h700_input_queue_init(&q);
    assert(!h700_input_queue_bind_service(NULL,&s));
    assert(!h700_input_queue_bind_service(&q,NULL));
    assert(h700_input_queue_bind_service(&q,&s));
    assert(s.abi_version==H700_INPUT_ABI_VERSION && s.struct_size==sizeof(s));
    assert(s.context==&q && s.drain==h700_input_queue_drain);
    assert(h700_input_queue_push(&q,H700_BTN_A,H700_INPUT_PRESSED));
    assert(s.drain(s.context,&e,1u)==1u);
    assert(e.button==H700_BTN_A && e.state==H700_INPUT_PRESSED);
}
static void test_deadline_debounce_and_reads(void) {
    mock_pio_t m={0}; h700_rg34xx_input_scan_io_v1_t io;
    h700_rg34xx_input_poller_v1_t p={0}; h700_input_queue_t q;
    h700_input_event_t e; size_t pushed=77u;
    m.a=UINT32_MAX; m.e=UINT32_MAX; io=io_for(&m); h700_input_queue_init(&q);
    assert(h700_rg34xx_input_poller_init_v1(&p,&io,&q,100u,20u,10u)==0);
    assert(h700_rg34xx_input_poller_step_v1(&p,99u,&pushed)==H700_RG34XX_INPUT_POLLER_NOT_DUE);
    assert(pushed==0u && m.reads==0u);
    assert(h700_rg34xx_input_poller_step_v1(&p,100u,&pushed)==0);
    assert(pushed==0u && m.reads==2u && p.next_poll_ms==120u);
    m.a &= ~((uint32_t)1u<<2); /* X on PA2 active-low. */
    assert(h700_rg34xx_input_poller_step_v1(&p,119u,&pushed)==H700_RG34XX_INPUT_POLLER_NOT_DUE);
    assert(m.reads==2u);
    assert(h700_rg34xx_input_poller_step_v1(&p,120u,&pushed)==0);
    assert(pushed==0u && m.reads==4u && p.next_poll_ms==140u);
    assert(h700_rg34xx_input_poller_step_v1(&p,140u,&pushed)==0);
    assert(pushed==1u && m.reads==6u);
    assert(h700_input_queue_drain(&q,&e,1u)==1u);
    assert(e.button==H700_BTN_X && e.state==H700_INPUT_PRESSED);
    for(size_t i=0;i<m.reads;i+=2u) {
        assert(m.offsets[i]==H700_RG34XX_PIO_PA_DATA_OFFSET);
        assert(m.offsets[i+1u]==H700_RG34XX_PIO_PE_DATA_OFFSET);
    }
}
static void test_late_calls_coalesce(void) {
    mock_pio_t m={0}; h700_rg34xx_input_scan_io_v1_t io;
    h700_rg34xx_input_poller_v1_t p={0}; h700_input_queue_t q; size_t n=0;
    m.a=UINT32_MAX; m.e=UINT32_MAX; io=io_for(&m); h700_input_queue_init(&q);
    assert(h700_rg34xx_input_poller_init_v1(&p,&io,&q,0u,10u,0u)==0);
    assert(h700_rg34xx_input_poller_step_v1(&p,0u,&n)==0 && m.reads==2u);
    assert(h700_rg34xx_input_poller_step_v1(&p,1000u,&n)==0);
    assert(m.reads==4u && p.next_poll_ms==1010u);
    assert(h700_rg34xx_input_poller_step_v1(&p,1009u,&n)==H700_RG34XX_INPUT_POLLER_NOT_DUE);
    assert(m.reads==4u);
    assert(h700_rg34xx_input_poller_step_v1(&p,1010u,&n)==0 && m.reads==6u);
}
static void test_zero_debounce_is_immediate(void) {
    mock_pio_t m={0}; h700_rg34xx_input_scan_io_v1_t io;
    h700_rg34xx_input_poller_v1_t p={0}; h700_input_queue_t q; h700_input_event_t e; size_t n=0;
    m.a=UINT32_MAX & ~((uint32_t)1u<<2); m.e=UINT32_MAX;
    io=io_for(&m); h700_input_queue_init(&q);
    assert(h700_rg34xx_input_poller_init_v1(&p,&io,&q,5u,20u,0u)==0);
    assert(h700_rg34xx_input_poller_step_v1(&p,5u,&n)==0 && n==1u);
    assert(h700_input_queue_drain(&q,&e,1u)==1u);
    assert(e.button==H700_BTN_X && e.state==H700_INPUT_PRESSED);
}
static void test_invalid_and_overflow_fail_closed(void) {
    mock_pio_t m={0}; h700_rg34xx_input_scan_io_v1_t io;
    h700_rg34xx_input_poller_v1_t p={0}; h700_input_queue_t q; size_t n=77u;
    m.a=UINT32_MAX; m.e=UINT32_MAX; io=io_for(&m); h700_input_queue_init(&q);
    assert(h700_rg34xx_input_poller_init_v1(&p,&io,&q,0u,0u,0u)==H700_RG34XX_INPUT_POLLER_ERR_ARGUMENT);
    assert(!p.initialized && m.reads==0u);
    io.abi_version++;
    assert(h700_rg34xx_input_poller_init_v1(&p,&io,&q,0u,10u,0u)==H700_RG34XX_INPUT_POLLER_ERR_ABI);
    io=io_for(&m);
    assert(h700_rg34xx_input_poller_init_v1(&p,&io,&q,UINT64_MAX-5u,10u,0u)==0);
    assert(h700_rg34xx_input_poller_step_v1(&p,UINT64_MAX-5u,&n)==H700_RG34XX_INPUT_POLLER_ERR_TIME_RANGE);
    assert(n==0u && m.reads==0u);
    assert(h700_rg34xx_input_poller_step_v1(NULL,0u,&n)==H700_RG34XX_INPUT_POLLER_ERR_ARGUMENT);
    assert(h700_rg34xx_input_poller_step_v1(&p,0u,NULL)==H700_RG34XX_INPUT_POLLER_ERR_ARGUMENT);
}
int main(void) {
    test_service_descriptor(); test_deadline_debounce_and_reads();
    test_late_calls_coalesce(); test_zero_debounce_is_immediate();
    test_invalid_and_overflow_fail_closed();
    puts("H700 RG34XX caller-driven poller host tests passed.");
    return 0;
}
