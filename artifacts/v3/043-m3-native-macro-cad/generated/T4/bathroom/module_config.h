#pragma once
#include "care_v3.h"
#ifdef __cplusplus
extern "C" {
#endif
#ifndef CARE_MODULE_INSTANCE_DEFINED
#define CARE_MODULE_INSTANCE_DEFINED
typedef struct { const char *id, *kind, *part; int timer; } module_instance_t;
#endif
extern const module_instance_t bathroom_modules[8];
care_v3_config_t bathroom_config(uint32_t generation);
#ifdef __cplusplus
}
#endif
