/**
 * 内置公历节日（自动按年份生成日期）
 *
 * 与 `festival.ts` 中的手动配置合并后参与匹配：区间更短优先；区间长度相同时 **手动配置优先于内置**。
 * 农历春节/中秋等需农历库的可在 `festival.ts` 用手动区间覆盖。
 *
 * 含少量「动态公历」规则（感恩节、母亲节、父亲节等按星期推算）。
 *
 * @module config/modules/festival.builtin
 */

import hb from "@imgs/ceremony/hb.png";
import sd from "@imgs/ceremony/sd.png";
import yd from "@imgs/ceremony/yd.png";
import type { FestivalConfig } from "@/types/config";

function pad2(n: number) {
  return String(n).padStart(2, "0");
}

function ymd(year: number, month: number, day: number): string {
  return `${year}-${pad2(month)}-${pad2(day)}`;
}

/** month 为 1～12 */
function nthWeekdayOfMonth(year: number, month: number, weekday: number, nth: number): number {
  const month0 = month - 1;
  let seen = 0;
  for (let d = 1; d <= 31; d++) {
    const dt = new Date(year, month0, d);
    if (dt.getMonth() !== month0) break;
    if (dt.getDay() === weekday) {
      seen++;
      if (seen === nth) return d;
    }
  }
  return 1;
}

/** 美国感恩节：11 月第四个星期四 */
function thanksgivingUsDay(year: number): number {
  let count = 0;
  for (let d = 1; d <= 30; d++) {
    if (new Date(year, 10, d).getDay() === 4) {
      count++;
      if (count === 4) return d;
    }
  }
  return 26;
}

/** 单条公历规则（同年同月，不做跨年区间；`endDay` 与 `day` 须同月） */
interface SolarRule {
  name: string;
  month: number;
  day: number;
  endDay?: number;
  image: string;
  count?: number;
  fireworkInterval?: number;
}

const BUILTIN_SOLAR_RULES: SolarRule[] = [
  {
    name: "元旦",
    month: 1,
    day: 1,
    image: yd,
    count: 5,
    fireworkInterval: 900,
  },
  {
    name: "中国人民警察节",
    month: 1,
    day: 10,
    image: yd,
    count: 3,
  },
  {
    name: "情人节",
    month: 2,
    day: 14,
    image: hb,
    count: 4,
    fireworkInterval: 1000,
  },
  {
    name: "妇女节",
    month: 3,
    day: 8,
    image: yd,
    count: 3,
  },
  {
    name: "植树节",
    month: 3,
    day: 12,
    image: yd,
    count: 3,
  },
  {
    name: "消费者权益日",
    month: 3,
    day: 15,
    image: yd,
    count: 3,
  },
  {
    name: "愚人节",
    month: 4,
    day: 1,
    image: yd,
    count: 3,
  },
  {
    name: "清明节",
    month: 4,
    day: 4,
    endDay: 6,
    image: yd,
    count: 3,
    fireworkInterval: 1100,
  },
  {
    name: "世界地球日",
    month: 4,
    day: 22,
    image: yd,
    count: 3,
  },
  {
    name: "世界读书日",
    month: 4,
    day: 23,
    image: yd,
    count: 3,
  },
  {
    name: "劳动节",
    month: 5,
    day: 1,
    endDay: 5,
    image: yd,
    count: 4,
    fireworkInterval: 1000,
  },
  {
    name: "青年节",
    month: 5,
    day: 4,
    image: yd,
    count: 3,
  },
  {
    name: "护士节",
    month: 5,
    day: 12,
    image: yd,
    count: 3,
  },
  {
    name: "儿童节",
    month: 6,
    day: 1,
    image: yd,
    count: 4,
  },
  {
    name: "世界环境日",
    month: 6,
    day: 5,
    image: yd,
    count: 3,
  },
  {
    name: "建党节",
    month: 7,
    day: 1,
    image: hb,
    count: 4,
    fireworkInterval: 950,
  },
  {
    name: "建军节",
    month: 8,
    day: 1,
    image: hb,
    count: 4,
  },
  {
    name: "全民健身日",
    month: 8,
    day: 8,
    image: yd,
    count: 3,
  },
  {
    name: "中国人民抗日战争胜利纪念日",
    month: 9,
    day: 3,
    image: hb,
    count: 4,
  },
  {
    name: "教师节",
    month: 9,
    day: 10,
    image: yd,
    count: 3,
  },
  {
    name: "国庆节",
    month: 10,
    day: 1,
    endDay: 7,
    image: hb,
    count: 6,
    fireworkInterval: 850,
  },
  {
    name: "程序员节",
    month: 10,
    day: 24,
    image: yd,
    count: 5,
    fireworkInterval: 900,
  },
  {
    name: "万圣节",
    month: 10,
    day: 31,
    image: sd,
    count: 3,
  },
  {
    name: "双十一",
    month: 11,
    day: 11,
    image: hb,
    count: 4,
  },
  {
    name: "国家宪法日",
    month: 12,
    day: 4,
    image: yd,
    count: 3,
  },
  {
    name: "平安夜",
    month: 12,
    day: 24,
    image: sd,
    count: 4,
    fireworkInterval: 950,
  },
  {
    name: "圣诞节",
    month: 12,
    day: 25,
    image: sd,
    count: 4,
  },
];

function buildDynamicSolarFestivals(year: number): FestivalConfig[] {
  const motherDay = nthWeekdayOfMonth(year, 5, 0, 2);
  const fatherDay = nthWeekdayOfMonth(year, 6, 0, 3);
  const thanksgiving = thanksgivingUsDay(year);

  const dynamics: SolarRule[] = [
    {
      name: "母亲节",
      month: 5,
      day: motherDay,
      image: hb,
      count: 3,
    },
    {
      name: "父亲节",
      month: 6,
      day: fatherDay,
      image: hb,
      count: 3,
    },
    {
      name: "感恩节",
      month: 11,
      day: thanksgiving,
      image: yd,
      count: 3,
      fireworkInterval: 1000,
    },
  ];

  return dynamics.map((r) => {
    const date = ymd(year, r.month, r.day);
    const endDate = r.endDay !== undefined ? ymd(year, r.month, r.endDay) : undefined;
    return {
      name: r.name,
      date,
      endDate,
      image: r.image,
      count: r.count,
      fireworkInterval: r.fireworkInterval,
    };
  });
}

/**
 * 生成本年度内置公历节日配置（可直接与手动 `festivalConfigList` 合并）
 */
export function buildBuiltinSolarFestivals(year: number): FestivalConfig[] {
  const staticPart = BUILTIN_SOLAR_RULES.map((r) => {
    const date = ymd(year, r.month, r.day);
    const endDate = r.endDay !== undefined ? ymd(year, r.month, r.endDay) : undefined;
    return {
      name: r.name,
      date,
      endDate,
      image: r.image,
      count: r.count,
      fireworkInterval: r.fireworkInterval,
    };
  });
  return [...staticPart, ...buildDynamicSolarFestivals(year)];
}
