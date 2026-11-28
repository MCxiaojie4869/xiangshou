<script setup lang="ts">
import { computed } from "vue";
import { resolveMediaUrl } from "@/api/request";
import {
  getCategoryIcon,
  getCategoryShortLabel,
  getCategoryTone,
} from "@/utils/safetyGuides";

defineOptions({
  options: {
    styleIsolation: "apply-shared",
  },
});

const props = withDefaults(
  defineProps<{
    imageUrl?: string | null;
    category?: string | null;
    pinCount?: number;
    size?: "xs" | "sm" | "md" | "lg";
    clickable?: boolean;
  }>(),
  {
    imageUrl: null,
    category: "",
    pinCount: 0,
    size: "md",
    clickable: false,
  },
);

const emit = defineEmits<{
  click: [];
}>();

const resolvedPhotoUrl = computed(() => resolveMediaUrl(props.imageUrl));
const toneClass = computed(() => `tone-${getCategoryTone(props.category || "")}`);
const categoryIcon = computed(() => getCategoryIcon(props.category || ""));
const shortLabel = computed(() => getCategoryShortLabel(props.category || ""));
const showFallbackLabel = computed(
  () => !resolvedPhotoUrl.value && (props.size === "md" || props.size === "lg"),
);

function handleTap(): void {
  if (props.clickable) {
    emit("click");
  }
}
</script>

<template>
  <view
    class="med-avatar"
    :class="[
      `size-${size}`,
      resolvedPhotoUrl ? 'has-photo' : `is-fallback ${toneClass}`,
      { 'is-clickable': clickable },
    ]"
    :data-avatar-kind="resolvedPhotoUrl ? 'photo' : 'fallback'"
    @click="handleTap"
  >
    <template v-if="resolvedPhotoUrl">
      <image :src="resolvedPhotoUrl" mode="aspectFill" class="ma-photo" />
      <text v-if="pinCount > 0" class="ma-pin-badge">📌{{ pinCount }}</text>
    </template>
    <template v-else>
      <image :src="categoryIcon" mode="aspectFit" class="ma-cat-icon" />
      <text v-if="showFallbackLabel" class="ma-cat-label">{{ shortLabel }}</text>
    </template>
  </view>
</template>

<style scoped>
.med-avatar {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  flex-shrink: 0;
  box-sizing: border-box;
}

.med-avatar.is-clickable {
  cursor: pointer;
}

.size-xs {
  width: 36px;
  height: 36px;
  border-radius: 8px;
}

.size-sm {
  width: 42px;
  height: 42px;
  border-radius: 9px;
}

.size-md {
  width: 52px;
  height: 52px;
  border-radius: 10px;
}

.size-lg {
  width: 64px;
  height: 64px;
  border-radius: 12px;
}

.med-avatar.has-photo {
  border: 1px solid #C8DDD7;
  background-color: #F2F7F5;
}

.ma-photo {
  width: 100%;
  height: 100%;
  display: block;
}

.ma-pin-badge {
  position: absolute;
  right: 2px;
  top: 2px;
  font-size: 9px;
  font-weight: 700;
  color: #FFFFFF;
  background-color: rgba(198, 40, 40, 0.9);
  padding: 1px 4px;
  border-radius: 999px;
  line-height: 1.2;
}

.size-lg .ma-pin-badge {
  font-size: 10px;
  padding: 1px 5px;
}

.med-avatar.is-fallback {
  border: 1px solid #D9E7E2;
  gap: 2px;
}

.tone-fever {
  background: linear-gradient(155deg, #EEF8F5 0%, #DFEFEA 100%);
  border-color: #C4DFD6;
}

.tone-eye {
  background: linear-gradient(155deg, #EEF6FD 0%, #DEECF9 100%);
  border-color: #C2DAF2;
}

.tone-stomach {
  background: linear-gradient(155deg, #F0FAF4 0%, #DFF3E7 100%);
  border-color: #C0E4CF;
}

.tone-wound {
  background: linear-gradient(155deg, #FDF4EF 0%, #FAE5DA 100%);
  border-color: #F0CABB;
}

.tone-child {
  background: linear-gradient(155deg, #FFF9EB 0%, #FDEEC8 100%);
  border-color: #F4DC9A;
}

.tone-chronic {
  background: linear-gradient(155deg, #F4F3FD 0%, #E7E4FA 100%);
  border-color: #D2CDF4;
}

.tone-other {
  background: linear-gradient(155deg, #F1F5F8 0%, #E2EBF0 100%);
  border-color: #C7D6DF;
}

.ma-cat-icon {
  display: block;
}

.size-xs .ma-cat-icon {
  width: 20px;
  height: 20px;
}

.size-sm .ma-cat-icon {
  width: 24px;
  height: 24px;
}

.size-md .ma-cat-icon {
  width: 25px;
  height: 25px;
}

.size-lg .ma-cat-icon {
  width: 32px;
  height: 32px;
}

.ma-cat-label {
  font-size: 9px;
  font-weight: 700;
  color: #3C564F;
  line-height: 1;
}

.size-lg .ma-cat-label {
  font-size: 11px;
  margin-top: 1px;
}
</style>
