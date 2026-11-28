import type { ActionType, ExpiryStatus, TargetGroup } from "@/api/types";

export const STATUS_META: Record<
  ExpiryStatus,
  { label: string; badgeClass: string }
> = {
  SAFE: { label: "安全", badgeClass: "badge-safe" },
  WARNING: { label: "临期关注", badgeClass: "badge-warning" },
  URGENT: { label: "紧急预警", badgeClass: "badge-urgent" },
  EXPIRED: { label: "已过期", badgeClass: "badge-expired" },
  EMPTY: { label: "无库存", badgeClass: "badge-empty" },
};

export const ACTION_META: Record<
  ActionType,
  { label: string; badgeClass: string }
> = {
  IN: { label: "入库", badgeClass: "action-in" },
  OUT_FEFO: { label: "用药取用", badgeClass: "action-out" },
  OPEN: { label: "标记开封", badgeClass: "action-open" },
  DISCARD: { label: "过期/废弃清理", badgeClass: "action-discard" },
};

export const PRESET_CATEGORIES = [
  "感冒解热",
  "呼吸止咳",
  "消化肠胃",
  "五官眼科",
  "口腔咽喉",
  "皮肤用药",
  "外伤消毒",
  "抗过敏",
  "慢病常备",
  "儿童常备",
  "维生素营养",
  "其他常备",
] as const;

export const LOCATION_HINT_EXAMPLES = [
  "客厅药箱",
  "主卧床头抽屉",
  "冰箱冷藏层",
] as const;

export const PRESET_UNITS = ["盒", "粒", "片", "瓶", "袋", "支", "管"];

export const TARGET_GROUPS: TargetGroup[] = ["成人通用", "儿童专用", "老人慢病"];

export const OPEN_SHELF_PRESETS = [
  { label: "滴眼液 28天", days: 28 },
  { label: "糖浆/混悬液 30天", days: 30 },
  { label: "消毒液 90天", days: 90 },
  { label: "眼药膏 30天", days: 30 },
];

export function formatQty(qty: number): string {
  const rounded = Math.round(qty * 10000) / 10000;
  return Number.isFinite(rounded) ? String(rounded) : "0";
}

function pad2(value: number): string {
  return value < 10 ? `0${value}` : String(value);
}

export function getTodayIso(): string {
  const now = new Date();
  return `${now.getFullYear()}-${pad2(now.getMonth() + 1)}-${pad2(now.getDate())}`;
}

export function addDaysIso(baseIso: string, days: number): string {
  const parts = baseIso.split("-").map((p) => Number(p));
  if (parts.length !== 3 || parts.some((n) => Number.isNaN(n))) {
    return baseIso;
  }
  const dt = new Date(parts[0], parts[1] - 1, parts[2]);
  dt.setDate(dt.getDate() + days);
  return `${dt.getFullYear()}-${pad2(dt.getMonth() + 1)}-${pad2(dt.getDate())}`;
}

export function computePreviewEffectiveDate(
  expireDate: string,
  openedAt: string,
  openShelfDays: number,
): string {
  if (!expireDate || !openedAt || !Number.isFinite(openShelfDays) || openShelfDays <= 0) {
    return expireDate || "";
  }
  const openedDeadline = addDaysIso(openedAt, Math.floor(openShelfDays));
  return openedDeadline < expireDate ? openedDeadline : expireDate;
}

export function formatDateTime(iso: string): string {
  if (!iso) return "";
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) {
    return iso.slice(0, 16).replace("T", " ");
  }
  return `${dt.getFullYear()}-${pad2(dt.getMonth() + 1)}-${pad2(dt.getDate())} ${pad2(dt.getHours())}:${pad2(dt.getMinutes())}`;
}

export function formatRemainingText(remainingDays: number | null): string {
  if (remainingDays === null || remainingDays === undefined) return "暂无效期";
  if (remainingDays <= 0) {
    return remainingDays === 0 ? "今日到期" : `已过期 ${Math.abs(remainingDays)} 天`;
  }
  return `剩余 ${remainingDays} 天`;
}
