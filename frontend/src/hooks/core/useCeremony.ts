/**
 * useCeremony - 节日烟花管理
 *
 * 根据当前日期匹配内置与手动节日配置，在节日当天自动播放节日烟花。
 * 同一区间有多条配置时，日期区间更短者优先；区间长度相同则手动配置优先。
 * 每个用户每个自然日只自动播放一次（由 setting store 按自然日记录）。
 *
 * 全局 **Ctrl+Shift+P** / **⌘+Shift+P** 仍可手动触发礼花，详见
 * `src/config/modules/festival.ts` 和 `src/layouts/fa-fireworks-effect/index.vue`。
 *
 * @module useCeremony
 * @author FastapiAdmin Team
 */

import { useIntervalFn, useTimeoutFn } from "@vueuse/core";
import { storeToRefs } from "pinia";
import { computed } from "vue";
import { useSettingsStore } from "@stores";
import { mittBus, formatToDate } from "@utils";
import { festivalConfigList } from "@/config/modules/festival";
import { buildBuiltinSolarFestivals } from "@/config/modules/festival.builtin";
import type { FestivalConfig } from "@/types/config";

/** 手动配置 + 内置公历节日合并项（内部排序用） */
type TaggedFestival = FestivalConfig & { _origin: "manual" | "builtin" };

const FESTIVAL_CONFIG = {
  /** 初始延迟（毫秒） */
  INITIAL_DELAY: 300,
  /** 烟花播放间隔（毫秒） */
  FIREWORK_INTERVAL: 1000,
  /** 默认烟花播放次数 */
  DEFAULT_FIREWORKS_COUNT: 3,
} as const;

/**
 * 节日烟花管理
 */
export function useCeremony() {
  const settingStore = useSettingsStore();
  const { isShowFireworks } = storeToRefs(settingStore);

  let fireworksInterval: { pause: () => void } | null = null;

  /**
   * 检查日期是否在节日范围内
   * @param currentDate 当前日期
   * @param festivalDate 节日开始日期
   * @param festivalEndDate 节日结束日期（可选）
   */
  const isDateInRange = (
    currentDate: string,
    festivalDate: string,
    festivalEndDate?: string
  ): boolean => {
    if (!festivalEndDate) {
      // 单日节日
      return currentDate === festivalDate;
    }

    // 跨日期节日
    const current = new Date(currentDate);
    const start = new Date(festivalDate);
    const end = new Date(festivalEndDate);

    return current >= start && current <= end;
  };

  /** 区间越短越「具体」，重叠时优先展示 */
  const festivalRangeSpanDays = (item: FestivalConfig): number => {
    if (!item.endDate) return 1;
    const s = new Date(item.date).getTime();
    const e = new Date(item.endDate).getTime();
    return Math.max(1, Math.round((e - s) / 86400000) + 1);
  };

  const pickFestivalWinner = (candidates: TaggedFestival[]): TaggedFestival | undefined => {
    if (!candidates.length) return undefined;
    const sorted = [...candidates];
    sorted.sort((a, b) => {
      const spanDiff = festivalRangeSpanDays(a) - festivalRangeSpanDays(b);
      if (spanDiff !== 0) return spanDiff;
      if (a._origin !== b._origin) return a._origin === "manual" ? -1 : 1;
      return 0;
    });
    return sorted[0];
  };

  /** 内置公历 + 手动配置（当年） */
  const mergedFestivalEntries = computed<TaggedFestival[]>(() => {
    const year = new Date().getFullYear();
    const builtin = buildBuiltinSolarFestivals(year).map((f) => ({
      ...f,
      _origin: "builtin" as const,
    }));
    const manual = festivalConfigList.map((f) => ({
      ...f,
      _origin: "manual" as const,
    }));
    return [...builtin, ...manual];
  });

  /** 当前日期命中的节日烟花配置 */
  const currentFestivalData = computed((): FestivalConfig | undefined => {
    const currentDate = formatToDate(new Date());
    const matches = mergedFestivalEntries.value.filter((item) =>
      isDateInRange(currentDate, item.date, item.endDate)
    );
    const winnerTagged = pickFestivalWinner(matches);
    if (!winnerTagged) return undefined;

    const row = { ...winnerTagged };
    delete (row as Partial<TaggedFestival>)._origin;
    return row;
  });

  /**
   * 标记「今日已完成烟花流程」，用于 store 按自然日防抖（与节日配置的 date 字段无关）
   */
  const updateFestivalDate = () => {
    settingStore.setFestivalDate(formatToDate(new Date()));
  };

  /** 触发烟花效果 */
  const triggerFirework = () => {
    mittBus.emit("triggerFireworks", currentFestivalData.value?.image);
  };

  /** 完成烟花流程后记录今日已播放 */
  const finishFireworks = () => {
    settingStore.setholidayFireworksLoaded(true);
    updateFestivalDate();
  };

  /** 启动烟花循环 */
  const startFireworksLoop = () => {
    const cur = currentFestivalData.value;
    let playedCount = 0;
    const count = cur?.count ?? FESTIVAL_CONFIG.DEFAULT_FIREWORKS_COUNT;
    const intervalMs = cur?.fireworkInterval ?? FESTIVAL_CONFIG.FIREWORK_INTERVAL;

    const { pause } = useIntervalFn(() => {
      triggerFirework();
      playedCount++;

      if (playedCount >= count) {
        pause();
        finishFireworks();
      }
    }, intervalMs);

    fireworksInterval = { pause };
  };

  /** 开启节日庆祝：当天首次进入且命中节日配置时播放烟花 */
  const openFestival = () => {
    if (!currentFestivalData.value || !isShowFireworks.value) return;

    const { start } = useTimeoutFn(startFireworksLoop, FESTIVAL_CONFIG.INITIAL_DELAY);
    start();
  };

  /** 清理烟花效果 */
  const cleanup = () => {
    if (fireworksInterval) {
      fireworksInterval.pause();
      fireworksInterval = null;
    }
  };

  return {
    openFestival,
    cleanup,
    currentFestivalData,
  };
}
