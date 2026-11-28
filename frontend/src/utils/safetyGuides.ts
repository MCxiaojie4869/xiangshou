export interface SafetyGuideItem {
  id: string;
  tag: string;
  title: string;
  rule: string;
  detail: string;
  tone: "teal" | "amber" | "crimson";
}

export const SAFETY_GUIDES: SafetyGuideItem[] = [
  {
    id: "eye-drops",
    tag: "开封效期折算",
    title: "滴眼液开封后 28 天即失效",
    rule: "有效截止日 = min(包装效期, 开封日 + 28天)",
    detail:
      "即使包装盒标注有效期还有一年，滴眼液一旦开封接触空气，微生物污染风险显著升高，建议 28 天内用完，超期请直接清理。",
    tone: "amber",
  },
  {
    id: "syrup",
    tag: "儿童常用",
    title: "糖浆与混悬液开封后约 30 天",
    rule: "美林混悬液 / 止咳糖浆开封后建议 1 个月内用完",
    detail:
      "儿童口服混悬液与糖浆含糖量较高，开封后易滋生细菌或析出沉淀。每次开封请在箱守内点击「标记开封」，系统将自动折算并预警。",
    tone: "amber",
  },
  {
    id: "fefo",
    tag: "科学用药原则",
    title: "FEFO 先到期先出，杜绝隐形过期",
    rule: "同药多批号取用时，优先消耗最快到期的安全批次",
    detail:
      "家庭常备退烧药、感冒药常同时存在多盒不同批号。使用「快速取用 (FEFO)」可自动跳过已过期批次，并优先扣减临近到期库存。",
    tone: "teal",
  },
  {
    id: "expired-lock",
    tag: "安全红线",
    title: "已过期药品系统强制锁定",
    rule: "剩余天数 ≤ 0 天禁止普通取用，仅支持过期清理",
    detail:
      "过期药物不仅药效下降，还可能产生有害降解产物（如硝酸甘油片、抗生素类）。请及时通过「过期清理」归零并按垃圾分类妥善处置。",
    tone: "crimson",
  },
];

export type CategoryTone =
  | "eye"
  | "stomach"
  | "wound"
  | "child"
  | "chronic"
  | "fever"
  | "other";

export function getCategoryTone(category: string = ""): CategoryTone {
  if (
    category.includes("眼") ||
    category.includes("五官") ||
    category.includes("口腔") ||
    category.includes("咽喉")
  ) {
    return "eye";
  }
  if (
    category.includes("胃") ||
    category.includes("消化") ||
    category.includes("肠")
  ) {
    return "stomach";
  }
  if (
    category.includes("外伤") ||
    category.includes("消毒") ||
    category.includes("过敏") ||
    category.includes("皮肤")
  ) {
    return "wound";
  }
  if (category.includes("儿童") || category.includes("小儿")) {
    return "child";
  }
  if (
    category.includes("慢病") ||
    category.includes("心脑") ||
    category.includes("降压") ||
    category.includes("降糖") ||
    category.includes("维生") ||
    category.includes("营养")
  ) {
    return "chronic";
  }
  if (
    category.includes("感冒") ||
    category.includes("解热") ||
    category.includes("退烧") ||
    category.includes("镇痛") ||
    category.includes("呼吸") ||
    category.includes("止咳")
  ) {
    return "fever";
  }
  return "other";
}

export function getCategoryShortLabel(category: string = ""): string {
  if (category.includes("口腔") || category.includes("咽喉")) return "口腔";
  if (category.includes("眼")) return "眼科";
  if (category.includes("五官")) return "五官";
  if (category.includes("皮肤")) return "皮肤";
  if (
    category.includes("胃") ||
    category.includes("消化") ||
    category.includes("肠")
  ) {
    return "肠胃";
  }
  if (category.includes("外伤") || category.includes("消毒")) return "外伤";
  if (category.includes("过敏")) return "过敏";
  if (category.includes("儿童") || category.includes("小儿")) return "儿童";
  if (category.includes("慢病")) return "慢病";
  if (category.includes("维生") || category.includes("营养")) return "营养";
  if (category.includes("呼吸") || category.includes("止咳")) return "止咳";
  if (
    category.includes("感冒") ||
    category.includes("解热") ||
    category.includes("镇痛") ||
    category.includes("退烧")
  ) {
    return "感冒";
  }
  if (category.includes("其他")) return "其他";
  const clean = category.trim();
  return clean ? clean.slice(0, 2) : "其他";
}

export function getCategoryIcon(category: string = ""): string {
  const tone = getCategoryTone(category);
  if (tone === "eye") return "/static/icons/cat-eye.png";
  if (tone === "stomach") return "/static/icons/cat-stomach.png";
  if (tone === "wound") return "/static/icons/cat-bandage.png";
  if (tone === "child") return "/static/icons/cat-child.png";
  if (tone === "chronic") return "/static/icons/cat-heart.png";
  if (tone === "fever") return "/static/icons/cat-fever.png";
  return "/static/icons/cat-other.png";
}
