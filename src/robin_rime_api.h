#pragma once

#include <rime_api.h>

#ifdef __cplusplus
extern "C" {
#endif

Bool robin_config_get_map_item(const RimeConfig* config, const char* path,
                               const char* key, RimeConfig* output);

#ifdef __cplusplus
}
#endif
