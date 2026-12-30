
# Select only host files required for this product, excluding unrelated tests.
k60e_host_files := $(filter $(HOST_OUT_ROOT)/%,$(modules_to_install))
.PHONY: k60e-host
k60e-host: $(k60e_host_files)
ifeq ($(strip $(k60e_host_files)),)
  $(error Missing K60E host install targets)
endif
