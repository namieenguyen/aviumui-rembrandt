
# Select only files already required by this product. The global "host" and
# "native" goals also include modules outside the ROM's dependency graph.
k60e_host_files := $(filter $(HOST_OUT_ROOT)/%,$(modules_to_install))
k60e_native_files := $(filter $(TARGET_OUT)/bin/% $(TARGET_OUT)/lib/% $(TARGET_OUT)/lib64/%,$(modules_to_install))
.PHONY: k60e-host k60e-native
k60e-host: $(k60e_host_files)
k60e-native: $(k60e_native_files)
ifneq ($(strip $(k60e_host_files)),)
  ifneq ($(strip $(k60e_native_files)),)
    $(info K60E stages: $(words $(k60e_host_files)) host and $(words $(k60e_native_files)) native files)
  else
    $(error Missing K60E native install targets)
  endif
else
  $(error Missing K60E host install targets)
endif
