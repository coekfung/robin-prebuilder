cmake_minimum_required(VERSION 3.25)
project(robin-prebuilder LANGUAGES C CXX)

if(NOT ANDROID OR NOT ANDROID_ABI STREQUAL "arm64-v8a" OR NOT ANDROID_PLATFORM STREQUAL "android-31")
    message(FATAL_ERROR "Use build.py to configure Android API 31 for arm64-v8a")
endif()

set(src "${CMAKE_CURRENT_SOURCE_DIR}/build/src")
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_POLICY_DEFAULT_CMP0077 NEW)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
set(BUILD_SHARED_LIBS OFF)
set(BUILD_TESTING OFF)
option(ROBIN_THINLTO "Build ThinLTO bitcode archives" OFF)
if(ROBIN_THINLTO)
    add_compile_options(-flto=thin)
endif()
add_compile_options(-g0 "-ffile-prefix-map=${CMAKE_CURRENT_SOURCE_DIR}=." "-ffile-prefix-map=${CMAKE_ANDROID_NDK}=ndk")
add_compile_definitions(BOOST_DISABLE_CURRENT_LOCATION BOOST_ALL_NO_EMBEDDED_GDB_SCRIPTS)

set(LEVELDB_BUILD_TESTS OFF)
set(LEVELDB_BUILD_BENCHMARKS OFF)
set(LEVELDB_INSTALL OFF)
add_subdirectory("${src}/leveldb" leveldb EXCLUDE_FROM_ALL)
set(YAML_CPP_BUILD_TOOLS OFF)
set(YAML_CPP_BUILD_TESTS OFF)
add_subdirectory("${src}/yaml-cpp" yaml-cpp EXCLUDE_FROM_ALL)
set(ENABLE_TOOLS OFF)
add_subdirectory("${src}/marisa" marisa EXCLUDE_FROM_ALL)
set(USE_SYSTEM_MARISA ON)
set(LIBMARISA marisa)
add_subdirectory("${src}/opencc" opencc EXCLUDE_FROM_ALL)
file(MAKE_DIRECTORY "${CMAKE_CURRENT_BINARY_DIR}/include")
file(CREATE_LINK "${src}/opencc/src" "${CMAKE_CURRENT_BINARY_DIR}/include/opencc" SYMBOLIC)

file(GLOB lua_sources "${src}/lua/src/*.c")
list(REMOVE_ITEM lua_sources "${src}/lua/src/lua.c" "${src}/lua/src/luac.c")
add_library(lua_static STATIC ${lua_sources})
target_include_directories(lua_static PUBLIC "${src}/lua/src")
target_compile_definitions(lua_static PUBLIC LUA_COMPAT_5_3 PRIVATE LUA_USE_POSIX LUA_USE_DLOPEN)

set(RIME_ENABLE_LOGGING ON)
configure_file("${src}/librime/src/rime/build_config.h.in" include/rime/build_config.h)
file(GLOB_RECURSE engine_sources "${src}/librime/src/rime/*.cc")
file(GLOB_RECURSE plugin_sources "${src}/librime-lua/src/*.cc" "${src}/librime-lua/src/*.c")
add_library(rime STATIC
    src/robin_rime_api.cpp
    "${src}/librime/src/rime_api.cc"
    "${src}/librime/src/rime_api_stdbool.cc"
    ${engine_sources} ${plugin_sources}
)
target_include_directories(rime PUBLIC "${src}/librime/src" PRIVATE "${CMAKE_CURRENT_BINARY_DIR}/include")
target_include_directories(rime SYSTEM PRIVATE "${src}/boost" "${src}/librime/include")
target_compile_definitions(rime PRIVATE RIME_VERSION="${RIME_VERSION}" "RIME_EXTRA_MODULES=(lua)"
    BOOST_DLL_USE_STD_FS YAML_CPP_STATIC_DEFINE)
target_link_libraries(rime PUBLIC lua_static leveldb libopencc marisa yaml-cpp log dl)

install(TARGETS rime lua_static leveldb libopencc marisa yaml-cpp ARCHIVE DESTINATION "${ANDROID_ABI}")
install(FILES
    "${src}/librime/src/rime_api.h"
    "${src}/librime/src/rime_levers_api.h"
    src/robin_rime_api.h
    DESTINATION "${ANDROID_ABI}"
)
