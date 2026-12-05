LOCAL_PATH := $(call my-dir)
ifeq ($(TARGET_DEVICE),CN7c)
include $(call all-subdir-makefiles,$(LOCAL_PATH))
endif
