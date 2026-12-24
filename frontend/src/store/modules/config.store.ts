/**
 * 系统配置状态管理模块
 *
 * 轻量版本：系统参数管理接口已移除，配置保留为本地状态，
 * 供标题、Logo、登录页等现有页面通过既有键名读取（缺省时页面使用内置默认值）。
 *
 * @module store/modules/config.store
 */
import { store } from "@stores";
import { defineStore } from "pinia";
import { ref } from "vue";

/** 兼容既有 `configData[key].config_value` 的读取方式 */
export interface ConfigItem {
  config_key?: string;
  config_value?: string;
  [key: string]: unknown;
}

export const useConfigStore = defineStore(
  "configStore",
  () => {
    const configData = ref<Record<string, ConfigItem>>({});
    const isConfigLoaded = ref(false);
    const configLoading = ref(false);

    /** 配置只来源于本地，保留该入口以兼容既有调用方 */
    async function getConfig(_force = false) {
      isConfigLoaded.value = true;
    }

    return {
      configData,
      isConfigLoaded,
      configLoading,
      getConfig,
    };
  },
  {
    persist: {
      key: "config",
      storage: localStorage,
      pick: ["configData", "isConfigLoaded"],
    },
  }
);

export function useConfigStoreHook() {
  return useConfigStore(store);
}
