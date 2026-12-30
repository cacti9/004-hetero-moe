#pragma once
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
int nano_start(void);
/* Synchronous, host buffers: x/y [rows,768], ids and final weights [rows,10].
   Nonzero return is fatal, output unusable. Main decoder ordinals only. */
int nano_forward(unsigned ordinal, unsigned rows, const float *x, const int32_t *ids,
                 const float *weights, float *y);
int nano_stop(void);
#ifdef __cplusplus
}
#endif
