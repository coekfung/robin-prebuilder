#include "robin_rime_api.h"

#include <memory>
#include <rime/config.h>

extern "C" Bool robin_config_get_map_item(const RimeConfig* config, const char* path,
                                          const char* key, RimeConfig* output) {
    if (!config || !config->ptr || !path || !key || !output || output->ptr) return False;
    try {
        const auto map = static_cast<rime::Config*>(config->ptr)->GetMap(path);
        if (!map) return False;
        const auto item = map->Get(key);
        if (!item) return False;
        auto result = std::make_unique<rime::Config>();
        *result = item;
        output->ptr = result.release();
        return True;
    } catch (...) {
        return False;
    }
}
