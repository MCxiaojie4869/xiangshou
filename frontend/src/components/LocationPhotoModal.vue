<script setup lang="ts">
import { computed, ref, watch } from "vue";
import {
  deleteLocationPhotoApi,
  listLocationPhotosApi,
  upsertLocationPhotoApi,
} from "@/api/family";
import { resolveMediaUrl } from "@/api/request";
import type { LocationPhotoOut } from "@/api/types";
import { compressImageToBase64 } from "@/utils/image";

defineOptions({
  options: {
    styleIsolation: "apply-shared",
  },
});

const props = withDefaults(
  defineProps<{
    visible: boolean;
    locations: string[];
    initialLocation?: string;
    currentMedicineLocation?: string;
    canSwitchMedicineLocation?: boolean;
  }>(),
  {
    initialLocation: "",
    currentMedicineLocation: "",
    canSwitchMedicineLocation: false,
  },
);

const emit = defineEmits<{
  close: [];
  updated: [];
  "move-location": [locationName: string];
}>();

const loading = ref(false);
const saving = ref(false);
const photos = ref<LocationPhotoOut[]>([]);
const selectedLocation = ref("");
const noteInput = ref("");

const mergedLocations = computed<string[]>(() => {
  const seen = new Set<string>();
  const ordered: string[] = [];
  const pushUnique = (loc?: string) => {
    const clean = (loc || "").trim();
    if (clean && !seen.has(clean)) {
      seen.add(clean);
      ordered.push(clean);
    }
  };
  pushUnique(props.initialLocation);
  for (const l of props.locations) pushUnique(l);
  for (const p of photos.value) pushUnique(p.location_name);
  return ordered;
});

const photoMap = computed<Record<string, LocationPhotoOut>>(() => {
  const map: Record<string, LocationPhotoOut> = {};
  for (const item of photos.value) {
    map[item.location_name] = item;
  }
  return map;
});

const activePhoto = computed<LocationPhotoOut | null>(
  () => photoMap.value[selectedLocation.value] || null,
);

watch(
  () => props.visible,
  (isVisible) => {
    if (isVisible) {
      selectedLocation.value =
        props.initialLocation.trim() || mergedLocations.value[0] || "";
      loadPhotos();
    }
  },
);

watch(selectedLocation, () => {
  noteInput.value = activePhoto.value?.note || "";
});

async function loadPhotos(): Promise<void> {
  loading.value = true;
  try {
    photos.value = await listLocationPhotosApi();
    if (!selectedLocation.value || !mergedLocations.value.includes(selectedLocation.value)) {
      selectedLocation.value =
        props.initialLocation.trim() || mergedLocations.value[0] || "";
    }
    noteInput.value = activePhoto.value?.note || "";
  } catch {
    // handled by request wrapper
  } finally {
    loading.value = false;
  }
}

function selectLocation(loc: string): void {
  selectedLocation.value = loc;
  noteInput.value = photoMap.value[loc]?.note || "";
}

function handleUploadPhoto(): void {
  if (saving.value || !selectedLocation.value) return;
  uni.chooseImage({
    count: 1,
    sizeType: ["compressed"],
    sourceType: ["album", "camera"],
    success: async (res) => {
      const path = res.tempFilePaths?.[0];
      if (!path) return;
      saving.value = true;
      try {
        const b64 = await compressImageToBase64(path, 960, 0.8);
        const saved = await upsertLocationPhotoApi({
          location_name: selectedLocation.value,
          image_base64: b64,
          note: noteInput.value.trim() || null,
        });
        photos.value = [
          saved,
          ...photos.value.filter((p) => p.location_name !== saved.location_name),
        ];
        noteInput.value = saved.note || "";
        uni.showToast({ title: `已保存「${saved.location_name}」实景照`, icon: "success" });
        emit("updated");
      } catch {
        // handled in wrapper or toast
      } finally {
        saving.value = false;
      }
    },
  });
}

async function handleSaveNote(): Promise<void> {
  if (saving.value || !activePhoto.value) return;
  saving.value = true;
  try {
    const saved = await upsertLocationPhotoApi({
      location_name: selectedLocation.value,
      note: noteInput.value.trim() || null,
    });
    photos.value = [
      saved,
      ...photos.value.filter((p) => p.location_name !== saved.location_name),
    ];
    uni.showToast({ title: "已更新位置找药提示", icon: "success" });
    emit("updated");
  } catch {
    // handled in wrapper
  } finally {
    saving.value = false;
  }
}

async function handleDeletePhoto(): Promise<void> {
  if (saving.value || !activePhoto.value) return;
  const target = selectedLocation.value;
  saving.value = true;
  try {
    await deleteLocationPhotoApi(target);
    photos.value = photos.value.filter((p) => p.location_name !== target);
    noteInput.value = "";
    uni.showToast({ title: "已移除位置实景照", icon: "none" });
    emit("updated");
  } catch {
    // handled in wrapper
  } finally {
    saving.value = false;
  }
}

function handlePreviewPhoto(): void {
  if (!activePhoto.value) return;
  const full = resolveMediaUrl(activePhoto.value.image_url);
  uni.previewImage({ current: full, urls: [full] });
}
</script>

<template>
  <view
    v-if="visible"
    class="loc-mask xs-mask-in"
    @click="!saving && emit('close')"
  >
    <view class="loc-card xs-pop-in" @click.stop>
      <view class="loc-head">
        <view>
          <text class="loc-title">收纳位置实景图</text>
          <text class="loc-sub">
            拍下家里药箱抽屉实景与位置备注，家人找药不用翻箱倒柜
          </text>
        </view>
        <text class="loc-close" @click="!saving && emit('close')">关闭</text>
      </view>

      <view v-if="!loading && mergedLocations.length === 0" class="loc-no-locations-box">
        <text class="loc-no-locations-title">暂未创建家庭存放位置</text>
        <text class="loc-no-locations-sub">
          请先在「录入药品」时手动添加家里的药箱位置，之后即可在这里为每个位置拍摄收纳实景照
        </text>
      </view>

      <template v-else>
        <!-- 位置切换胶囊 -->
        <view class="loc-chips">
          <view
            v-for="loc in mergedLocations"
            :key="loc"
            class="loc-chip xs-pressable"
            :class="{ 'is-active': selectedLocation === loc }"
            @click="selectLocation(loc)"
          >
            <text class="loc-chip-text">{{ loc }}</text>
            <text v-if="photoMap[loc]" class="loc-chip-has">图</text>
          </view>
        </view>

        <view v-if="loading" class="loc-loading">
          <text class="loc-loading-text">正在加载位置实景照片...</text>
        </view>

        <template v-else-if="activePhoto">
          <view class="loc-preview-box xs-pressable" @click="handlePreviewPhoto">
            <image
              :src="resolveMediaUrl(activePhoto.image_url)"
              mode="aspectFill"
              class="loc-preview-img"
            />
            <text class="loc-preview-badge">点击大图查看</text>
          </view>
        </template>

        <view
          v-else
          class="loc-empty-upload xs-pressable"
          @click="handleUploadPhoto"
        >
          <text class="loc-empty-title">
            {{ saving ? "正在上传实景照..." : `📷 拍一张「${selectedLocation}」收纳实景照` }}
          </text>
          <text class="loc-empty-sub">
            拍摄抽屉、药盒架或冰箱门层实景，方便全家人快速取药
          </text>
        </view>

        <view class="loc-note-group">
          <text class="loc-note-label">找药小提示（选填）</text>
          <input
            v-model="noteInput"
            class="loc-note-input"
            type="text"
            maxlength="120"
            placeholder="如：电视柜左侧第二层抽屉"
          />
        </view>

        <view class="loc-actions">
          <button
            class="btn-primary loc-action-btn xs-pressable"
            :disabled="saving"
            @click="handleUploadPhoto"
          >
            {{ saving ? "上传中..." : activePhoto ? "更换实景照" : "上传实景照" }}
          </button>
          <button
            v-if="activePhoto"
            class="btn-outline loc-action-btn xs-pressable"
            :disabled="saving"
            @click="handleSaveNote"
          >
            保存备注
          </button>
        </view>

        <button
          v-if="
            canSwitchMedicineLocation &&
            selectedLocation &&
            selectedLocation !== currentMedicineLocation
          "
          class="btn-outline loc-move-btn xs-pressable"
          :disabled="saving"
          data-testid="modal-move-to-location-btn"
          @click="emit('move-location', selectedLocation)"
        >
          将当前药品移至「{{ selectedLocation }}」
        </button>

        <text
          v-if="activePhoto"
          class="loc-del-link"
          @click="handleDeletePhoto"
        >
          移除「{{ selectedLocation }}」实景照片
        </text>
      </template>
    </view>
  </view>
</template>

<style scoped>
.loc-mask {
  position: fixed;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  z-index: 1200;
  background-color: rgba(17, 24, 22, 0.58);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
}

.loc-card {
  width: 100%;
  max-width: 440px;
  max-height: 88vh;
  overflow-y: auto;
  -webkit-overflow-scrolling: touch;
  background-color: #FFFFFF;
  border-radius: 16px;
  padding: 16px;
  box-shadow: 0 14px 34px rgba(17, 24, 22, 0.24);
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.loc-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
}

.loc-title {
  display: block;
  font-size: 16px;
  font-weight: 800;
  color: var(--text-main);
}

.loc-sub {
  display: block;
  font-size: 11px;
  color: var(--text-secondary);
  margin-top: 2px;
}

.loc-close {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary);
  flex-shrink: 0;
  cursor: pointer;
}

.loc-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.loc-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 10px;
  border-radius: 999px;
  background-color: #F4F7F6;
  border: 1px solid #DDE7E4;
  cursor: pointer;
}

.loc-chip.is-active {
  background-color: var(--color-primary);
  border-color: var(--color-primary);
}

.loc-chip-text {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-main);
}

.loc-chip.is-active .loc-chip-text {
  color: #FFFFFF;
}

.loc-chip-has {
  font-size: 10px;
  font-weight: 800;
  color: #FFFFFF;
  background-color: #0D7A6F;
  padding: 1px 5px;
  border-radius: 999px;
}

.loc-chip.is-active .loc-chip-has {
  background-color: rgba(255, 255, 255, 0.28);
}

.loc-loading {
  padding: 24px 8px;
  text-align: center;
}

.loc-loading-text {
  font-size: 12px;
  color: var(--text-secondary);
}

.loc-preview-box {
  position: relative;
  border-radius: 12px;
  overflow: hidden;
  border: 1px solid #C8DDD7;
  cursor: pointer;
}

.loc-preview-img {
  width: 100%;
  height: 196px;
  display: block;
}

.loc-preview-badge {
  position: absolute;
  right: 8px;
  bottom: 8px;
  font-size: 11px;
  font-weight: 700;
  color: #FFFFFF;
  background-color: rgba(17, 24, 22, 0.68);
  padding: 3px 9px;
  border-radius: 999px;
}

.loc-empty-upload {
  border: 1.5px dashed #9CD0C7;
  background-color: #F6FBF9;
  border-radius: 12px;
  padding: 20px 12px;
  text-align: center;
  cursor: pointer;
}

.loc-empty-title {
  display: block;
  font-size: 14px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.loc-empty-sub {
  display: block;
  font-size: 11px;
  color: var(--text-secondary);
  margin-top: 4px;
}

.loc-note-group {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.loc-note-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
}

.loc-note-input {
  width: 100%;
  height: 36px;
  background-color: #F6F9F8;
  border: 1px solid var(--border-line);
  border-radius: 8px;
  padding: 0 10px;
  font-size: 13px;
  color: var(--text-main);
}

.loc-actions {
  display: flex;
  gap: 8px;
}

.loc-action-btn {
  flex: 1;
  height: 40px;
  line-height: 38px;
  font-size: 13px;
}

.loc-del-link {
  text-align: center;
  font-size: 12px;
  font-weight: 600;
  color: #C62828;
  cursor: pointer;
  padding: 2px 0;
}

.loc-move-btn {
  width: 100%;
  height: 38px;
  line-height: 36px;
  font-size: 13px;
}

.loc-no-locations-box {
  background-color: #F6F9F8;
  border: 1px dashed #CBD9D4;
  border-radius: 12px;
  padding: 22px 14px;
  text-align: center;
}

.loc-no-locations-title {
  display: block;
  font-size: 14px;
  font-weight: 700;
  color: var(--text-main);
  margin-bottom: 6px;
}

.loc-no-locations-sub {
  display: block;
  font-size: 12px;
  color: var(--text-secondary);
  line-height: 1.5;
}
</style>
