cmake_minimum_required(VERSION 3.16)
project(bl4_reward_fixture LANGUAGES C CXX)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
add_executable(reward_fixture main.cpp engine.cpp ../reward_core.cpp)
set_property(TARGET reward_fixture PROPERTY INTERPROCEDURAL_OPTIMIZATION FALSE)
find_package(Threads REQUIRED)
target_link_libraries(reward_fixture PRIVATE Threads::Threads)
if(WIN32)
  include(FetchContent)
  # Original upstream BSD-2-Clause dependency, fetched unmodified only for this executable.
  FetchContent_Declare(minhook GIT_REPOSITORY https://github.com/TsudaKageyu/minhook.git GIT_TAG c3fcafdc10146beb5919319d0683e44e3c30d537)
  set(BUILD_SHARED_LIBS OFF CACHE BOOL "Use isolated static MinHook" FORCE)
  FetchContent_MakeAvailable(minhook)
  find_package(Python3 REQUIRED COMPONENTS Interpreter)
  execute_process(COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/../xp_site/prepare_minhook_continuation.py" "${minhook_SOURCE_DIR}"
    RESULT_VARIABLE relocation_patch_result)
  if(NOT relocation_patch_result EQUAL 0)
    message(FATAL_ERROR "Pinned MinHook continuation patch failed")
  endif()
  target_link_libraries(reward_fixture PRIVATE minhook)
  # Compile exactly the existing candidate gateway/decision with its Windows ABI.
  find_program(BL4_CLANGXX NAMES clang++ REQUIRED)
  find_program(BL4_CLANG NAMES clang REQUIRED)
  set(xpdir "${CMAKE_CURRENT_SOURCE_DIR}/../xp_site")
  set(xp_objects "${CMAKE_CURRENT_BINARY_DIR}/xp_decision.obj" "${CMAKE_CURRENT_BINARY_DIR}/xp_core.obj"
                 "${CMAKE_CURRENT_BINARY_DIR}/xp_gateway.obj" "${CMAKE_CURRENT_BINARY_DIR}/xp_witness.obj")
  add_custom_command(OUTPUT ${xp_objects}
    COMMAND "${BL4_CLANGXX}" --target=x86_64-pc-windows-msvc -std=c++17 -O2 -Wall -Wextra -Werror -fno-exceptions -fno-rtti -fno-stack-protector -mgeneral-regs-only -c "${xpdir}/decision.cpp" -o "${CMAKE_CURRENT_BINARY_DIR}/xp_decision.obj"
    COMMAND "${BL4_CLANGXX}" --target=x86_64-pc-windows-msvc -std=c++17 -O2 -Wall -Wextra -Werror -fno-exceptions -fno-rtti -fno-stack-protector -mgeneral-regs-only -c "${CMAKE_CURRENT_SOURCE_DIR}/../reward_core.cpp" -o "${CMAKE_CURRENT_BINARY_DIR}/xp_core.obj"
    COMMAND "${BL4_CLANG}" --target=x86_64-pc-windows-msvc -c "${xpdir}/gateway.S" -o "${CMAKE_CURRENT_BINARY_DIR}/xp_gateway.obj"
    COMMAND "${BL4_CLANG}" --target=x86_64-pc-windows-msvc -c "${xpdir}/windows_witness.S" -o "${CMAKE_CURRENT_BINARY_DIR}/xp_witness.obj"
    DEPENDS "${xpdir}/decision.cpp" "${xpdir}/gateway.S" "${xpdir}/windows_witness.S" "${CMAKE_CURRENT_SOURCE_DIR}/../reward_core.cpp"
    VERBATIM)
  set_source_files_properties(${xp_objects} PROPERTIES GENERATED TRUE EXTERNAL_OBJECT TRUE)
  add_executable(xp_gateway_witness "${xpdir}/windows_witness.cpp" ${xp_objects})
  target_link_libraries(xp_gateway_witness PRIVATE minhook Threads::Threads)
  set(entry_obj "${CMAKE_CURRENT_BINARY_DIR}/xp_entry_gateway.obj")
  set(entry_decision "${CMAKE_CURRENT_BINARY_DIR}/xp_entry_decision.obj")
  set(entry_core "${CMAKE_CURRENT_BINARY_DIR}/xp_entry_core.obj")
  add_custom_command(OUTPUT "${entry_obj}" "${entry_decision}" "${entry_core}"
    COMMAND "${BL4_CLANGXX}" --target=x86_64-pc-windows-msvc -std=c++17 -O2 -Wall -Wextra -Werror -fno-exceptions -fno-rtti -fno-stack-protector -mgeneral-regs-only -c "${xpdir}/decision.cpp" -o "${entry_decision}"
    COMMAND "${BL4_CLANGXX}" --target=x86_64-pc-windows-msvc -std=c++17 -O2 -Wall -Wextra -Werror -fno-exceptions -fno-rtti -fno-stack-protector -mgeneral-regs-only -c "${CMAKE_CURRENT_SOURCE_DIR}/../reward_core.cpp" -o "${entry_core}"
    COMMAND "${BL4_CLANG}" --target=x86_64-pc-windows-msvc -c "${xpdir}/entry_gateway.S" -o "${entry_obj}"
    DEPENDS "${xpdir}/entry_gateway.S" "${xpdir}/decision.cpp" "${CMAKE_CURRENT_SOURCE_DIR}/../reward_core.cpp" VERBATIM)
  set_source_files_properties("${entry_obj}" "${entry_decision}" "${entry_core}" PROPERTIES GENERATED TRUE EXTERNAL_OBJECT TRUE)
  add_custom_target(xp_entry_objects DEPENDS "${entry_obj}" "${entry_decision}" "${entry_core}")
  # Production-preparation and guarded transition library. No game receipt or F8 activation.
  add_library(bl4_xp_entry_preparation SHARED "${xpdir}/entry_prepare.cpp"
    "${xpdir}/trampoline_unwind.cpp" "${entry_decision}" "${entry_core}" "${entry_obj}")
  target_link_libraries(bl4_xp_entry_preparation PRIVATE minhook)
  add_dependencies(bl4_xp_entry_preparation xp_entry_objects)
  set(entry_target_obj "${CMAKE_CURRENT_BINARY_DIR}/xp_entry_witness_target.obj")
  add_custom_command(OUTPUT "${entry_target_obj}"
    COMMAND "${BL4_CLANG}" --target=x86_64-pc-windows-msvc -c "${xpdir}/entry_witness_target.S" -o "${entry_target_obj}"
    DEPENDS "${xpdir}/entry_witness_target.S" VERBATIM)
  set_source_files_properties("${entry_target_obj}" PROPERTIES GENERATED TRUE EXTERNAL_OBJECT TRUE)
  add_executable(xp_entry_witness "${xpdir}/entry_witness.cpp" "${xpdir}/entry_witness_target.cpp"
    "${xpdir}/trampoline_unwind.cpp" "${entry_target_obj}" "${entry_decision}" "${entry_core}" "${entry_obj}")
  target_link_libraries(xp_entry_witness PRIVATE minhook Threads::Threads)
  add_dependencies(xp_entry_witness xp_entry_objects bl4_xp_entry_preparation)
  set(unwind_obj "${CMAKE_CURRENT_BINARY_DIR}/unwind_witness_target.obj")
  add_custom_command(OUTPUT "${unwind_obj}"
    COMMAND "${BL4_CLANG}" --target=x86_64-pc-windows-msvc -c "${xpdir}/unwind_witness_target.S" -o "${unwind_obj}"
    DEPENDS "${xpdir}/unwind_witness_target.S" VERBATIM)
  set_source_files_properties("${unwind_obj}" PROPERTIES GENERATED TRUE EXTERNAL_OBJECT TRUE)
  add_executable(xp_unwind_witness "${xpdir}/trampoline_unwind.cpp" "${xpdir}/unwind_witness.cpp" "${unwind_obj}")
  target_link_libraries(xp_unwind_witness PRIVATE minhook)
  if(MSVC)
    target_compile_options(reward_fixture PRIVATE /W4 /WX)
  endif()
elseif(CMAKE_SYSTEM_NAME STREQUAL "Linux")
  target_link_options(reward_fixture PRIVATE -Wl,--wrap=fixture_reward)
  target_compile_options(reward_fixture PRIVATE -Wall -Wextra -Werror)
  set(xpdir "${CMAKE_CURRENT_SOURCE_DIR}/../xp_site")
  add_executable(xp_entry_witness "${xpdir}/entry_witness.cpp" "${xpdir}/entry_witness_target.cpp"
    "${xpdir}/entry_gateway.cpp" "${xpdir}/decision.cpp" ../reward_core.cpp)
  target_compile_options(xp_entry_witness PRIVATE -Wall -Wextra -Werror)
  target_link_libraries(xp_entry_witness PRIVATE Threads::Threads)
else()
  message(FATAL_ERROR "Only Linux and Windows are supported fixture hosts")
endif()
enable_testing()
add_test(NAME native_original_call_fixture COMMAND reward_fixture)

if(WIN32)
  add_test(NAME native_xp_gateway_witness COMMAND xp_gateway_witness)
  add_test(NAME native_xp_unwind_witness COMMAND xp_unwind_witness)
endif()
add_test(NAME native_xp_entry_witness COMMAND xp_entry_witness)
