# One target for each case of the class Planted in tests/test_boundary.py. The test configures this in a copy of the SDK.
cmake_minimum_required(VERSION 4.0)
project(Boundary LANGUAGES C)
include("${IMPOSSIBLE_SDK_DIR}/cmake/ImpossibleSDK.cmake")
set(private_h "${CMAKE_BINARY_DIR}/generated/im_private.h")

# Each case is a library with the function planted, and a program that calls it.
function(plant name source)
    add_library(${name}-lib STATIC "${source}")
    impossible_add_program(${name} CONSOLE TIER 0 SOURCES calls_planted.c)
    target_link_libraries(${name} PRIVATE ${name}-lib)
endfunction()

plant(no_fault no_fault.c)
plant(opens_a_file opens_a_file.c)
plant(looks_up_a_function looks_up_a_function.c)
plant(only_a_type only_a_type.c)
plant(names_a_private_one names_a_private_one.c)
plant(part "${IMPOSSIBLE_SDK_DIR}/parts/planted/planted.c")
target_compile_options(names_a_private_one-lib PRIVATE -include "${private_h}")
add_dependencies(names_a_private_one-lib ImpossibleWinImportsGen)

impossible_add_program(vendor CONSOLE TIER 0 SOURCES calls_planted.c)
target_link_libraries(vendor PRIVATE "${CMAKE_BINARY_DIR}/vendor.lib")
