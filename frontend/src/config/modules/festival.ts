/**
 * 节日烟花配置
 *
 * 内置公历节日由 `festival.builtin.ts` 按当前年份生成；如需补充农历节日或自定义日期，
 * 由「手动配置」与内置配置合并后参与匹配：日期区间更短者优先，区间长度相同时手动配置优先。
 *
 * ## 配置说明
 *
 * - name: 节日名称
 * - date: 节日开始日期（格式：YYYY-MM-DD）
 * - endDate: 节日结束日期（可选，用于跨日期节日）
 * - image: 烟花图片（需预先 import；空字符串表示默认几何粒子）
 * - count: 烟花播放次数（可选，默认为 3 次）
 * - fireworkInterval: 两次发射间隔毫秒（可选，默认 1000）
 *
 * ## 礼花图与快捷键补充
 *
 * - `image` 为红包碎屑 hb、雪花 sd、礼花筒 yd 等时，须在本文件顶部 import，勿手写路径字符串。
 * - 全局快捷键：**Ctrl + Shift + P**（Windows / Linux）或 **⌘ + Shift + P**（macOS）立即触发一发礼花；
 *   若当天命中某条节日配置则使用该配置的 `image`，否则为几何礼花。
 * - 实现：`src/layouts/fa-fireworks-effect/index.vue`（快捷键）、`src/hooks/core/useCeremony.ts`（自动连发）。
 *
 * ## 注意事项
 *
 * - 图片需要预先导入并在配置中引用；新增素材放在 `src/assets/images/ceremony/`，全局画布会预加载
 *   `festivalConfigList` 中所有非空 `image`。
 * - 跨日期节日会在整个日期范围内生效。
 * - 每个用户每个自然日「自动礼花」流程只会完整播放一次（由 setting store 按自然日记录）。
 *
 * @module config/modules/festival
 * @author FastapiAdmin Team
 */

import type { FestivalConfig } from "@/types/config";

/**
 * 手动节日烟花配置。示例：
 *
 * {
 *   name: "圣诞节",
 *   date: "2026-12-25",
 *   image: sd,
 *   count: 3,
 * }
 */
export const festivalConfigList: FestivalConfig[] = [];

export { buildBuiltinSolarFestivals } from "./festival.builtin";
