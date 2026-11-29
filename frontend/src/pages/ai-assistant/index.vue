<script setup lang="ts">
import { computed, nextTick, ref } from "vue";
import { onLoad, onShow } from "@dcloudio/uni-app";
import {
  aiAgentTurnApi,
  aiCabinetReportApi,
  aiReadLeafletApi,
  aiSafetyCheckApi,
} from "@/api/ai";
import { listLocationPhotosApi } from "@/api/family";
import { listHealthProfilesApi } from "@/api/healthProfile";
import { listMedicinesApi } from "@/api/medicine";
import { getTodayPlansApi } from "@/api/plans";
import type {
  AiAgentExecuteResponse,
  AiAgentNavLink,
  AiAgentPendingAction,
  AiAgentToolTrace,
  AiAgentTurnResponse,
  AiCabinetReportResponse,
  AiReadLeafletResponse,
  AiReferencedMedicine,
  AiSafetyCheckResponse,
  HealthProfileOut,
  LocationPhotoOut,
  MedicationPlanOut,
  MedicineListItem,
} from "@/api/types";
import AgentActionCard from "@/components/AgentActionCard.vue";
import MedicalDisclaimer from "@/components/MedicalDisclaimer.vue";
import MedicineAvatar from "@/components/MedicineAvatar.vue";
import MedicinePickerModal from "@/components/MedicinePickerModal.vue";
import PatientPickerModal from "@/components/PatientPickerModal.vue";
import { useMedicineStore } from "@/stores/medicine";
import { useUiStore } from "@/stores/ui";
import { useUserStore } from "@/stores/user";
import { formatQty } from "@/utils/format";
import { compressImageToBase64 } from "@/utils/image";
import { goHomeFallback, shouldShowHomeFallback } from "@/utils/nav";

const userStore = useUserStore();
const medicineStore = useMedicineStore();
const uiStore = useUiStore();

type AiTab = "chat" | "safety" | "leaflet";

interface ChatBubble {
  id: number;
  role: "user" | "assistant";
  content: string;
  imagesBase64?: string[];
  toolTraces?: AiAgentToolTrace[];
  referencedMedicines?: AiReferencedMedicine[];
  pendingActions?: AiAgentPendingAction[];
  navLinks?: AiAgentNavLink[];
  safetyAlerts?: string[];
  needDoctor?: boolean;
  mode?: string;
}

const MAX_AGENT_PHOTOS = 6;

const AGENT_STARTERS = [
  { tag: "查库存", icon: "🔍", text: "家里有哪些退烧或感冒可用药？" },
  { tag: "一句话录药", icon: "📦", text: "刚买了 1 盒连花清瘟，2027-10-01 到期，放客厅药箱" },
  { tag: "效期巡检", icon: "⏰", text: "最近有哪些快过期或该补货的药？" },
  { tag: "用药登记", icon: "💊", text: "刚刚给乐乐喝了 1 次美林" },
];

const MOCK_LEAFLET_PRESETS = [
  { label: "布洛芬缓释胶囊说明书", key: "布洛芬" },
  { label: "阿莫西林胶囊说明书", key: "阿莫西林" },
  { label: "玻璃酸钠滴眼液说明书", key: "滴眼液" },
];

const ready = ref(false);
const showHomeFallback = ref(false);
const activeTab = ref<AiTab>("chat");
const profiles = ref<HealthProfileOut[]>([]);
const medicines = ref<MedicineListItem[]>([]);
const locationPhotos = ref<LocationPhotoOut[]>([]);
const todayPlans = ref<MedicationPlanOut[]>([]);
const selectedPatientId = ref<number | null>(null);
const showPatientPicker = ref(false);

// Tab 1: Gemini-style AI Agent Hub + Briefing Report
const chatInput = ref("");
const pendingImages = ref<string[]>([]);
const expandedTraceIds = ref<Record<number, boolean>>({});
const scrollTargetId = ref("");
const asking = ref(false);
const chatList = ref<ChatBubble[]>([]);
let nextBubbleId = 1;

const familyLocations = computed<string[]>(() => {
  const seen = new Set<string>();
  const ordered: string[] = [];
  for (const loc of [
    ...medicines.value.map((m) => m.location),
    ...locationPhotos.value.map((p) => p.location_name),
  ]) {
    const clean = (loc || "").trim();
    if (clean && !seen.has(clean)) {
      seen.add(clean);
      ordered.push(clean);
    }
  }
  return ordered;
});

const loadingReport = ref(false);
const reportModalOpen = ref(false);
const cabinetReport = ref<AiCabinetReportResponse | null>(null);

// Tab 2: Safety Check
const selectedMedIds = ref<number[]>([]);
const showSafetyMedPicker = ref(false);
const checkingSafety = ref(false);
const safetyResult = ref<AiSafetyCheckResponse | null>(null);

// Tab 3: Leaflet Reader
const targetLeafletMedId = ref<number | null>(null);
const showLeafletMedPicker = ref(false);
const saveLeafletToMed = ref(true);
const readingLeaflet = ref(false);
const leafletResult = ref<AiReadLeafletResponse | null>(null);
const customLeafletMedName = ref("");

const usableMedicines = computed(() =>
  medicines.value.filter((m) => m.available_qty > 0),
);

const medicineById = computed(() => {
  const map = new Map<number, MedicineListItem>();
  for (const med of medicines.value) {
    map.set(med.id, med);
  }
  return map;
});

const selectedPatient = computed<HealthProfileOut | null>(() => {
  if (selectedPatientId.value === null) return null;
  return (
    profiles.value.find((hp) => hp.id === selectedPatientId.value) || null
  );
});

const selectedMedicines = computed<MedicineListItem[]>(() =>
  selectedMedIds.value
    .map((id) => medicineById.value.get(id))
    .filter((m): m is MedicineListItem => Boolean(m)),
);

const targetLeafletMed = computed<MedicineListItem | null>(() => {
  if (targetLeafletMedId.value === null) return null;
  return medicineById.value.get(targetLeafletMedId.value) || null;
});

const quickPlanImportInfo = computed(() => {
  const usableIds = new Set(usableMedicines.value.map((m) => m.id));
  const activePlans = todayPlans.value.filter(
    (p) => p.is_active && usableIds.has(p.med_id),
  );
  const patientPlans =
    selectedPatientId.value !== null
      ? activePlans.filter(
          (p) => p.patient_profile_id === selectedPatientId.value,
        )
      : [];
  const sourcePlans = patientPlans.length > 0 ? patientPlans : activePlans;
  const seen = new Set<number>();
  const ids: number[] = [];
  for (const p of sourcePlans) {
    if (!seen.has(p.med_id)) {
      seen.add(p.med_id);
      ids.push(p.med_id);
      if (ids.length >= 6) break;
    }
  }
  const label =
    patientPlans.length > 0 && selectedPatient.value
      ? `带入${selectedPatient.value.name}今日在服`
      : "一键带入今日在服药品";
  return { ids, label };
});

onLoad((options) => {
  const tab = options?.tab;
  if (tab === "chat" || tab === "safety" || tab === "leaflet") {
    activeTab.value = tab;
  }
  const medId = Number(options?.medId || 0);
  if (medId > 0) {
    selectedMedIds.value = [medId];
    targetLeafletMedId.value = medId;
  }
});

onShow(async () => {
  const authed = await userStore.ensureAuth();
  if (!authed) return;
  uiStore.hydrate();
  showHomeFallback.value = shouldShowHomeFallback();
  ready.value = true;
  try {
    const [hpList, medList, locPhotoList, plansRes] = await Promise.all([
      listHealthProfilesApi().catch(() => [] as HealthProfileOut[]),
      listMedicinesApi({}).catch(() => [] as MedicineListItem[]),
      listLocationPhotosApi().catch(() => [] as LocationPhotoOut[]),
      getTodayPlansApi().catch(() => null),
    ]);
    profiles.value = hpList;
    medicines.value = medList;
    locationPhotos.value = locPhotoList;
    todayPlans.value = plansRes?.plans || [];
  } catch {
    // handled cleanly
  }
});

function switchTab(tab: AiTab): void {
  activeTab.value = tab;
}

function goDetail(medId: number): void {
  uni.navigateTo({ url: `/pages/medicine-detail/index?id=${medId}` });
}

function markLeafletSavedInList(medId: number | null): void {
  if (!medId) return;
  const target = medicines.value.find((m) => m.id === medId);
  if (target) {
    target.has_leaflet_summary = true;
  }
}

function chooseAgentPhoto(): void {
  if (asking.value) return;
  const remaining = MAX_AGENT_PHOTOS - pendingImages.value.length;
  if (remaining <= 0) {
    uni.showToast({ title: `单次最多上传 ${MAX_AGENT_PHOTOS} 张图片`, icon: "none" });
    return;
  }
  uni.chooseImage({
    count: remaining,
    sizeType: ["compressed", "original"],
    sourceType: ["album", "camera"],
    success: async (res) => {
      const rawPaths = res.tempFilePaths;
      const paths = (
        Array.isArray(rawPaths) ? rawPaths : rawPaths ? [rawPaths] : []
      ).slice(0, remaining);
      if (paths.length === 0) return;
      if (paths.length > 1) {
        uni.showLoading({ title: `正在压缩 ${paths.length} 张图片...` });
      }
      try {
        const compressedList = await Promise.all(
          paths.map((p) => compressImageToBase64(p, 1080, 0.78)),
        );
        const existingSet = new Set(pendingImages.value);
        for (const item of compressedList) {
          if (item && !existingSet.has(item) && pendingImages.value.length < MAX_AGENT_PHOTOS) {
            existingSet.add(item);
            pendingImages.value.push(item);
          }
        }
      } catch (err) {
        uni.showToast({
          title: err instanceof Error ? err.message : "图片处理失败",
          icon: "none",
        });
      } finally {
        if (paths.length > 1) {
          try {
            uni.hideLoading();
          } catch {
            // ignore
          }
        }
      }
    },
  });
}

function removePendingPhoto(idx: number): void {
  pendingImages.value.splice(idx, 1);
}

function clearPendingPhotos(): void {
  pendingImages.value = [];
}

function previewChatPhotos(urls: string[], currentIdx: number): void {
  if (!urls || urls.length === 0) return;
  uni.previewImage({
    urls,
    current: urls[currentIdx] || urls[0],
  });
}

async function scrollToBottom(): Promise<void> {
  scrollTargetId.value = "";
  await nextTick();
  scrollTargetId.value = "agent-scroll-bottom";
}

function startNewChat(): void {
  if (asking.value) return;
  chatList.value = [];
  pendingImages.value = [];
  expandedTraceIds.value = {};
  scrollTargetId.value = "";
}

function openMicroDisclaimer(): void {
  uni.showModal({
    title: "医疗安全提示",
    content:
      "箱守 AI 管家仅用于家庭药箱整理、库存检索与健康科普参考，不构成临床医疗诊断、处方或用药建议。实际用药请以纸质说明书与执业医师/药师意见为准；如症状持续或加重，请立即就医。",
    showCancel: false,
    confirmText: "知道了",
  });
}

function toggleTrace(bubbleId: number): void {
  expandedTraceIds.value[bubbleId] = !expandedTraceIds.value[bubbleId];
}

function openNavLink(link: AiAgentNavLink): void {
  if (link.nav_type === "reLaunch") {
    uni.reLaunch({ url: link.url });
  } else {
    uni.navigateTo({ url: link.url });
  }
}

async function handleActionExecuted(_res: AiAgentExecuteResponse): Promise<void> {
  try {
    const [medList, locPhotoList] = await Promise.all([
      listMedicinesApi({}).catch(() => medicines.value),
      listLocationPhotosApi().catch(() => locationPhotos.value),
    ]);
    medicines.value = medList;
    locationPhotos.value = locPhotoList;
    medicineStore.fetchDashboard().catch(() => undefined);
    medicineStore.fetchMedicines().catch(() => undefined);
  } catch {
    // non-blocking
  }
}

async function sendQuestion(presetText?: string): Promise<void> {
  const q = (presetText ?? chatInput.value).trim();
  const imgs = presetText ? [] : [...pendingImages.value];
  if (!q && imgs.length === 0) {
    uni.showToast({ title: "请输入指令或上传药盒照片", icon: "none" });
    return;
  }
  if (!presetText) {
    chatInput.value = "";
    pendingImages.value = [];
  }

  chatList.value.push({
    id: nextBubbleId++,
    role: "user",
    content:
      q ||
      (imgs.length > 1
        ? `请识别这 ${imgs.length} 张药盒照片并准备入库确认卡`
        : "请识别这张药盒照片并准备入库确认卡"),
    imagesBase64: imgs.length > 0 ? imgs : undefined,
  });
  await scrollToBottom();

  const history = chatList.value
    .slice(-7, -1)
    .map((m) => ({ role: m.role, content: m.content }));

  asking.value = true;
  await scrollToBottom();
  try {
    const res: AiAgentTurnResponse = await aiAgentTurnApi({
      message: q,
      images_base64: imgs.length > 0 ? imgs : undefined,
      patient_profile_id: selectedPatientId.value,
      history,
    });
    chatList.value.push({
      id: nextBubbleId++,
      role: "assistant",
      content: res.answer,
      imagesBase64: imgs.length > 0 ? imgs : undefined,
      toolTraces: res.tool_traces,
      referencedMedicines: res.referenced_medicines,
      pendingActions: res.pending_actions,
      navLinks: res.nav_links,
      safetyAlerts: res.safety_alerts,
      needDoctor: res.need_doctor,
      mode: res.mode,
    });
  } catch (err) {
    const detail =
      err instanceof Error && err.message
        ? err.message
        : "暂时未能连接到 AI 管家大模型，请检查网络或密钥配置后重试。";
    chatList.value.push({
      id: nextBubbleId++,
      role: "assistant",
      content: detail,
    });
  } finally {
    asking.value = false;
    await scrollToBottom();
  }
}

async function openCabinetReport(): Promise<void> {
  loadingReport.value = true;
  try {
    cabinetReport.value = await aiCabinetReportApi();
    reportModalOpen.value = true;
  } catch {
    // handled in request wrapper
  } finally {
    loadingReport.value = false;
  }
}

function onSafetyMedsConfirmed(ids: number[]): void {
  selectedMedIds.value = ids;
}

function removeSelectedMed(medId: number): void {
  selectedMedIds.value = selectedMedIds.value.filter((id) => id !== medId);
}

function clearSelectedMeds(): void {
  selectedMedIds.value = [];
}

function importTodayPlans(): void {
  const { ids } = quickPlanImportInfo.value;
  if (ids.length === 0) {
    uni.showToast({ title: "当前暂无可带入的在库计划药品", icon: "none" });
    return;
  }
  selectedMedIds.value = [...ids];
  uni.showToast({
    title: `已带入 ${ids.length} 种今日在服药品`,
    icon: "none",
  });
}

function onLeafletMedConfirmed(medId: number | null): void {
  targetLeafletMedId.value = medId;
}

async function runSafetyCheck(): Promise<void> {
  if (selectedMedIds.value.length === 0) {
    uni.showToast({ title: "请至少选择 1 种要核查的药品", icon: "none" });
    return;
  }
  checkingSafety.value = true;
  try {
    safetyResult.value = await aiSafetyCheckApi({
      medicine_ids: selectedMedIds.value,
      patient_profile_id: selectedPatientId.value,
    });
  } catch {
    // handled in request wrapper
  } finally {
    checkingSafety.value = false;
  }
}

function chooseLeafletPhoto(): void {
  uni.chooseImage({
    count: 1,
    sizeType: ["compressed", "original"],
    sourceType: ["album", "camera"],
    success: async (res) => {
      const rawPaths = res.tempFilePaths;
      const path = Array.isArray(rawPaths) ? rawPaths[0] : rawPaths;
      if (!path) return;
      readingLeaflet.value = true;
      try {
        const compressed = await compressImageToBase64(path, 1280, 0.8);
        leafletResult.value = await aiReadLeafletApi({
          image_base64: compressed,
          medicine_id: targetLeafletMedId.value,
          medicine_name: customLeafletMedName.value.trim() || null,
          save_to_medicine: Boolean(
            saveLeafletToMed.value && targetLeafletMedId.value,
          ),
        });
        if (leafletResult.value.saved_to_medicine) {
          markLeafletSavedInList(targetLeafletMedId.value);
          uni.showToast({ title: "已提取并保存到药品档案", icon: "success" });
        }
      } catch (err) {
        uni.showToast({
          title: err instanceof Error ? err.message : "说明书识别失败",
          icon: "none",
        });
      } finally {
        readingLeaflet.value = false;
      }
    },
  });
}

async function runLeafletPresetOrName(mockKey?: string): Promise<void> {
  const medName =
    customLeafletMedName.value.trim() ||
    targetLeafletMed.value?.name ||
    null;

  if (!mockKey && !medName) {
    uni.showToast({ title: "请选择药箱药品或输入药品名称", icon: "none" });
    return;
  }

  readingLeaflet.value = true;
  try {
    leafletResult.value = await aiReadLeafletApi({
      medicine_id: targetLeafletMedId.value,
      medicine_name: medName,
      mock_sample: mockKey || null,
      save_to_medicine: Boolean(
        saveLeafletToMed.value && targetLeafletMedId.value,
      ),
    });
    if (leafletResult.value.saved_to_medicine) {
      markLeafletSavedInList(targetLeafletMedId.value);
      uni.showToast({ title: "已提炼并保存到药品详情页", icon: "success" });
    }
  } catch {
    // handled in request wrapper
  } finally {
    readingLeaflet.value = false;
  }
}

async function saveCurrentLeafletToTarget(): Promise<void> {
  if (!targetLeafletMedId.value) {
    uni.showToast({ title: "请先在上方选择要关联的药品", icon: "none" });
    return;
  }
  const medName =
    leafletResult.value?.medicine_name ||
    targetLeafletMed.value?.name ||
    null;
  readingLeaflet.value = true;
  try {
    leafletResult.value = await aiReadLeafletApi({
      medicine_id: targetLeafletMedId.value,
      medicine_name: medName,
      save_to_medicine: true,
      mock_sample: medName,
    });
    if (leafletResult.value.saved_to_medicine) {
      markLeafletSavedInList(targetLeafletMedId.value);
    }
    uni.showToast({ title: "已保存到该药品档案", icon: "success" });
  } catch {
    // handled
  } finally {
    readingLeaflet.value = false;
  }
}
</script>

<template>
  <view
    v-if="ready"
    class="page-shell ai-page"
    :class="{
      'is-care-mode': uiStore.careMode,
      'is-agent-shell': activeTab === 'chat',
    }"
  >
    <template v-if="activeTab !== 'chat'">
      <view class="top-bar">
        <text
          v-if="showHomeFallback"
          class="back-link"
          @click="goHomeFallback()"
        >
          ⌂ 回首页
        </text>
        <text v-else class="top-caption">结合实时库存与健康档案</text>
        <text class="top-tag">千问视觉 + DeepSeek 协同</text>
      </view>

      <!-- 顶部精简可展开医疗免责声明横条 -->
      <view style="margin-bottom: 10px">
        <MedicalDisclaimer variant="banner" />
      </view>
    </template>

    <!-- 顶部固定栏：三合一标签 + Agent 超精简上下文条 -->
    <view class="ai-header-dock">
      <view class="ai-tabs xs-fade-up">
        <view
          class="ai-tab"
          :class="{ 'is-active': activeTab === 'chat' }"
          @click="switchTab('chat')"
        >
          <text>AI 管家</text>
        </view>
        <view
          class="ai-tab"
          :class="{ 'is-active': activeTab === 'safety' }"
          @click="switchTab('safety')"
        >
          <text>用药安全查</text>
        </view>
        <view
          class="ai-tab"
          :class="{ 'is-active': activeTab === 'leaflet' }"
          @click="switchTab('leaflet')"
        >
          <text>拍读说明书</text>
        </view>
      </view>

      <!-- Tab 1（AI 管家）：超精简单行上下文条，把最大纵向空间留给对话 -->
      <view v-if="activeTab === 'chat'" class="agent-context-strip">
        <view
          v-if="profiles.length > 0"
          class="context-patient-pill xs-pressable"
          data-testid="patient-picker-trigger"
          @click="showPatientPicker = true"
        >
          <text class="context-patient-name">
            👤 {{ selectedPatient ? selectedPatient.name : "全家通用" }} ▾
          </text>
          <text
            v-if="selectedPatient && selectedPatient.allergies.length > 0"
            class="context-allergy-dot"
          >
            ⚠ {{ selectedPatient.allergies.join("、") }}
          </text>
        </view>
        <text v-else class="context-brand-hint">✦ 千问视觉 + DeepSeek</text>

        <view class="context-ops">
          <text
            class="context-chip-btn xs-pressable"
            @click="openCabinetReport"
          >
            {{ loadingReport ? "生成中..." : "体检简报" }}
          </text>
          <text
            v-if="chatList.length > 0"
            class="context-chip-btn is-new xs-pressable"
            data-testid="agent-new-chat-btn"
            @click="startNewChat"
          >
            新对话
          </text>
          <text
            v-if="showHomeFallback"
            class="context-chip-btn xs-pressable"
            @click="goHomeFallback()"
          >
            ⌂
          </text>
        </view>
      </view>
    </view>

    <!-- Tab 2 用药安全查保留完整关注用药人信息卡片 -->
    <view
      v-if="activeTab === 'safety' && profiles.length > 0"
      class="card patient-bar xs-fade-up xs-pressable"
      data-testid="patient-picker-trigger"
      @click="showPatientPicker = true"
    >
      <view class="patient-bar-left">
        <view class="patient-bar-head">
          <text class="patient-bar-label">当前关注用药人</text>
          <text class="patient-bar-age">
            {{ selectedPatient ? selectedPatient.age_group : "不限定个人" }}
          </text>
        </view>
        <view class="patient-bar-main">
          <text class="patient-bar-name">
            {{ selectedPatient ? selectedPatient.name : "全家通用" }}
          </text>
          <text
            v-if="selectedPatient && selectedPatient.allergies.length > 0"
            class="patient-bar-allergy"
          >
            ⚠ 过敏：{{ selectedPatient.allergies.join("、") }}
          </text>
          <text
            v-else-if="selectedPatient && selectedPatient.chronic_conditions.length > 0"
            class="patient-bar-chronic"
          >
            慢病：{{ selectedPatient.chronic_conditions.join("、") }}
          </text>
          <text v-else class="patient-bar-hint">
            自动联动过敏史与人群禁忌
          </text>
        </view>
      </view>
      <text class="patient-switch-btn">切换 ›</text>
    </view>

    <!-- ==================== Tab 1: Gemini 风格大滚动对话窗口 ==================== -->
    <view v-if="activeTab === 'chat'" class="agent-stage">
      <scroll-view
        scroll-y
        :scroll-into-view="scrollTargetId"
        scroll-with-animation
        class="gemini-scroll"
        data-testid="agent-chat-scroll"
      >
        <view class="gemini-scroll-inner">
          <!-- Gemini 风格居中欢迎态（尚未开始对话时） -->
          <view
            v-if="chatList.length === 0"
            class="gemini-welcome xs-fade-up"
            data-testid="agent-welcome-canvas"
          >
            <view class="welcome-orb">
              <text class="welcome-spark">✦</text>
            </view>
            <text class="welcome-greeting">
              你好，{{ userStore.user?.nickname || "家人" }}
            </text>
            <text class="welcome-sub">
              有什么药箱的事需要我帮忙？查库存、一句话录药、记取用、换位置，或拍张药盒发给我都可以
            </text>

            <view class="gemini-starter-grid">
              <view
                v-for="item in AGENT_STARTERS"
                :key="item.text"
                class="starter-tile xs-pressable"
                @click="sendQuestion(item.text)"
              >
                <view class="starter-tile-top">
                  <text class="starter-tile-icon">{{ item.icon }}</text>
                  <text class="starter-tile-tag">{{ item.tag }}</text>
                </view>
                <text class="starter-tile-text">{{ item.text }}</text>
              </view>
            </view>
          </view>

          <!-- 对话流 -->
          <view v-else class="gemini-thread">
            <view
              v-for="msg in chatList"
              :key="msg.id"
              class="msg-row"
              :class="msg.role === 'user' ? 'is-user' : 'is-ai'"
            >
              <!-- 用户消息胶囊 -->
              <view v-if="msg.role === 'user'" class="user-pill">
                <image
                  v-if="msg.imagesBase64 && msg.imagesBase64.length === 1"
                  :src="msg.imagesBase64[0]"
                  mode="aspectFill"
                  class="user-msg-photo"
                  @click="previewChatPhotos(msg.imagesBase64, 0)"
                />
                <view
                  v-else-if="msg.imagesBase64 && msg.imagesBase64.length > 1"
                  class="user-photo-grid"
                  data-testid="user-multi-photo-grid"
                >
                  <view
                    v-for="(src, pIdx) in msg.imagesBase64"
                    :key="pIdx"
                    class="user-photo-cell"
                    @click="previewChatPhotos(msg.imagesBase64, pIdx)"
                  >
                    <image :src="src" mode="aspectFill" class="user-photo-thumb" />
                    <text class="user-photo-idx">图{{ pIdx + 1 }}</text>
                  </view>
                </view>
                <text class="user-pill-text">{{ msg.content }}</text>
              </view>

              <!-- AI 管家开放式回复块 -->
              <view v-else class="ai-turn-block">
                <view class="ai-turn-head">
                  <view class="ai-turn-brand">
                    <text class="ai-turn-spark">✦</text>
                    <text class="ai-turn-name">箱守 AI 管家</text>
                  </view>
                  <text v-if="msg.mode" class="mode-badge">
                    {{ msg.mode.includes("deepseek") ? "DeepSeek" : msg.mode }}
                  </text>
                </view>

                <!-- 可折叠 Agent 工具执行轨迹条 -->
                <view
                  v-if="msg.toolTraces && msg.toolTraces.length > 0"
                  class="trace-bar"
                  data-testid="agent-tool-trace"
                  @click="toggleTrace(msg.id)"
                >
                  <view class="trace-head">
                    <text class="trace-head-text">
                      🔧 已调用 {{ msg.toolTraces.length }} 个药箱工具（{{ msg.toolTraces.map((t) => t.label).join(" → ") }}）
                    </text>
                    <text class="trace-toggle">
                      {{ expandedTraceIds[msg.id] ? "收起 ▴" : "详情 ▾" }}
                    </text>
                  </view>
                  <view v-if="expandedTraceIds[msg.id]" class="trace-detail-list">
                    <text
                      v-for="(t, idx) in msg.toolTraces"
                      :key="idx"
                      class="trace-detail-line"
                    >
                      • [{{ t.label }}] {{ t.summary }}
                    </text>
                  </view>
                </view>

                <view v-if="msg.needDoctor" class="doctor-alert">
                  <text class="doctor-alert-text">
                    ⚠ 就医提醒：该描述提示可能需专业诊疗，如持续发热或不适请尽快就医！
                  </text>
                </view>

                <view
                  v-if="msg.safetyAlerts && msg.safetyAlerts.length > 0"
                  class="safety-alert-box"
                >
                  <text
                    v-for="alert in msg.safetyAlerts"
                    :key="alert"
                    class="safety-alert-line"
                  >
                    • {{ alert }}
                  </text>
                </view>

                <text class="ai-turn-text">{{ msg.content }}</text>

                <!-- 交互式待确认操作卡片 -->
                <view
                  v-if="msg.pendingActions && msg.pendingActions.length > 0"
                  class="action-cards-stack"
                >
                  <AgentActionCard
                    v-for="act in msg.pendingActions"
                    :key="act.action_id"
                    :action="act"
                    :family-locations="familyLocations"
                    :location-photos="locationPhotos"
                    :health-profiles="profiles"
                    :attached-photos="msg.imagesBase64 || []"
                    @executed="handleActionExecuted"
                  />
                </view>

                <!-- 功能直达导航卡片 -->
                <view
                  v-if="msg.navLinks && msg.navLinks.length > 0"
                  class="nav-links-stack"
                >
                  <view
                    v-for="nav in msg.navLinks"
                    :key="nav.url + nav.title"
                    class="nav-shortcut-card xs-pressable"
                    @click="openNavLink(nav)"
                  >
                    <view class="nav-shortcut-left">
                      <text class="nav-shortcut-title">{{ nav.title }}</text>
                      <text class="nav-shortcut-sub">{{ nav.subtitle }}</text>
                    </view>
                    <text class="nav-shortcut-go">直达 ›</text>
                  </view>
                </view>

                <!-- 命中库存药品卡 -->
                <view
                  v-if="msg.referencedMedicines && msg.referencedMedicines.length > 0"
                  class="ref-section"
                >
                  <text class="ref-title">命中家里未过期库存（点击查看批号与取用）：</text>
                  <view class="ref-list">
                    <view
                      v-for="refMed in msg.referencedMedicines"
                      :key="refMed.id"
                      class="ref-item xs-pressable"
                      @click="goDetail(refMed.id)"
                    >
                      <view class="ref-left">
                        <MedicineAvatar
                          :image-url="medicineById.get(refMed.id)?.image_url"
                          :category="medicineById.get(refMed.id)?.category"
                          :pin-count="medicineById.get(refMed.id)?.photo_annotations?.length || 0"
                          size="xs"
                        />
                        <view class="ref-info">
                          <text class="ref-name">{{ refMed.name }}</text>
                          <text class="ref-sub">
                            {{ refMed.location }} · 余 {{ formatQty(refMed.available_qty) }}
                            {{ refMed.unit || "" }}
                          </text>
                        </view>
                      </view>
                      <text class="ref-go">详情 ›</text>
                    </view>
                  </view>
                </view>
              </view>
            </view>

            <!-- 思考中动态气泡 -->
            <view v-if="asking" class="ai-thinking-row">
              <text class="ai-turn-spark xs-dot-pulse">✦</text>
              <text class="ai-thinking-text">箱守 AI 管家正在检索药箱与调用工具...</text>
            </view>
          </view>

          <view id="agent-scroll-bottom" class="scroll-bottom-anchor" />
        </view>
      </scroll-view>

      <!-- 底部悬浮 Gemini 风格输入栏 -->
      <view class="gemini-composer-dock">
        <view
          v-if="pendingImages.length > 0"
          class="pending-photos-tray"
          data-testid="agent-pending-photos-tray"
        >
          <view class="pending-tray-head">
            <text class="pending-tray-title">
              已选 {{ pendingImages.length }}/{{ MAX_AGENT_PHOTOS }} 张（支持药盒多面或多种药）
            </text>
            <text class="pending-photo-remove" @click="clearPendingPhotos">清空</text>
          </view>
          <scroll-view scroll-x class="pending-photos-scroll">
            <view class="pending-photos-row">
              <view
                v-for="(src, idx) in pendingImages"
                :key="idx"
                class="pending-thumb-item"
              >
                <image
                  :src="src"
                  mode="aspectFill"
                  class="pending-thumb-img"
                  @click="previewChatPhotos(pendingImages, idx)"
                />
                <text class="pending-thumb-tag">图{{ idx + 1 }}</text>
                <text
                  class="pending-thumb-del"
                  :data-testid="`agent-remove-photo-${idx}`"
                  @click.stop="removePendingPhoto(idx)"
                >
                  ×
                </text>
              </view>
              <view
                v-if="pendingImages.length < MAX_AGENT_PHOTOS"
                class="pending-add-more xs-pressable"
                data-testid="agent-add-more-photo-btn"
                @click="chooseAgentPhoto"
              >
                <text class="pending-add-plus">+</text>
                <text class="pending-add-text">加图</text>
              </view>
            </view>
          </scroll-view>
        </view>

        <view class="gemini-composer-pill">
          <view
            class="composer-photo-btn xs-pressable"
            data-testid="agent-photo-btn"
            @click="chooseAgentPhoto"
          >
            <text class="composer-photo-icon">📷</text>
          </view>
          <input
            v-model="chatInput"
            class="composer-input"
            type="text"
            data-testid="agent-chat-input"
            placeholder="给箱守 AI 管家发消息，或拍照识别药盒..."
            @confirm="sendQuestion()"
          />
          <button
            class="composer-send-btn xs-pressable"
            :disabled="asking"
            data-testid="agent-send-btn"
            @click="sendQuestion()"
          >
            {{ asking ? "..." : "发送" }}
          </button>
        </view>

        <text class="composer-micro-disclaimer" @click="openMicroDisclaimer">
          AI 辅助整理与健康科普，不构成医疗诊断，用药请以说明书与医嘱为准 ›
        </text>
      </view>
    </view>

    <!-- ==================== Tab 2: 用药安全查 ==================== -->
    <view v-else-if="activeTab === 'safety'" class="tab-body xs-fade-up">
      <view class="card section-card">
        <text class="section-title">选择要同时服用/取用的药品（1~6 种）</text>
        <text class="section-sub">
          系统将结合成分规则、过敏史与儿童/慢病档案自动核查重复成分与禁忌风险
        </text>

        <!-- 弹出多选复选框选择器入口 -->
        <view
          class="picker-trigger-box xs-pressable"
          data-testid="open-safety-med-picker"
          @click="showSafetyMedPicker = true"
        >
          <view>
            <text class="picker-trigger-title">
              {{
                selectedMedIds.length > 0
                  ? `已选 ${selectedMedIds.length}/6 种联用药品`
                  : "从药箱勾选联用药品（多选复选框）"
              }}
            </text>
            <text class="picker-trigger-sub">
              支持按药名搜索、分类筛选与实物图核对
            </text>
          </view>
          <text class="picker-trigger-action">
            {{ selectedMedIds.length > 0 ? "调整勾选 ›" : "去勾选 ›" }}
          </text>
        </view>

        <!-- 一键带入今日计划在服药品 -->
        <view
          v-if="quickPlanImportInfo.ids.length > 0"
          class="quick-import-bar xs-pressable"
          data-testid="import-today-plans-btn"
          @click="importTodayPlans"
        >
          <text class="quick-import-text">
            📋 {{ quickPlanImportInfo.label }}（{{ quickPlanImportInfo.ids.length }} 种）
          </text>
          <text class="quick-import-action">一键带入 ›</text>
        </view>

        <!-- 已选联用药品卡片区 -->
        <view v-if="selectedMedicines.length > 0" class="selected-tray">
          <view class="tray-head">
            <text class="tray-title">待核查联用清单</text>
            <text class="tray-clear" @click="clearSelectedMeds">全部清空</text>
          </view>
          <view class="tray-list">
            <view
              v-for="med in selectedMedicines"
              :key="med.id"
              class="tray-item"
            >
              <MedicineAvatar
                :image-url="med.image_url"
                :category="med.category"
                :pin-count="med.photo_annotations?.length || 0"
                size="xs"
              />
              <view class="tray-info">
                <text class="tray-name">{{ med.name }}</text>
                <text class="tray-meta">
                  📍 {{ med.location }} · {{ med.target_group }}
                </text>
              </view>
              <text
                class="tray-remove"
                @click="removeSelectedMed(med.id)"
              >
                ×
              </text>
            </view>
          </view>
        </view>
        <view v-else class="tray-empty">
          <text class="tray-empty-text">
            尚未勾选药品，点击上方「去勾选」或一键带入今日在服药品
          </text>
        </view>

        <button
          class="btn-primary full-btn xs-pressable"
          :disabled="checkingSafety || selectedMedIds.length === 0"
          @click="runSafetyCheck"
        >
          {{
            checkingSafety
              ? "正在核查冲突..."
              : `一键安全核查（已选 ${selectedMedIds.length} 种）`
          }}
        </button>
      </view>

      <view
        v-if="safetyResult"
        class="card safety-res-card xs-fade-up"
        :class="`risk-${safetyResult.risk_level}`"
      >
        <view class="res-head">
          <text class="risk-pill" :class="`pill-${safetyResult.risk_level}`">
            {{
              safetyResult.risk_level === "danger"
                ? "高风险冲突 · 禁联用"
                : safetyResult.risk_level === "caution"
                  ? "需注意核对"
                  : "基础核查通过"
            }}
          </text>
          <text v-if="safetyResult.patient_name" class="res-patient">
            用药人：{{ safetyResult.patient_name }}
          </text>
        </view>

        <text class="res-summary">{{ safetyResult.summary }}</text>

        <view class="finding-list">
          <view
            v-for="(item, idx) in safetyResult.findings"
            :key="idx"
            class="finding-item"
            :class="`sev-${item.severity}`"
          >
            <text class="finding-title">{{ item.title }}</text>
            <text class="finding-detail">{{ item.detail }}</text>
          </view>
        </view>
        <view style="margin-top: 10px">
          <MedicalDisclaimer variant="compact" />
        </view>
      </view>
    </view>

    <!-- ==================== Tab 3: 拍读说明书 ==================== -->
    <view v-else class="tab-body xs-fade-up">
      <view class="card section-card">
        <text class="section-title">说明书“大字白话”提炼</text>
        <text class="section-sub">
          拍下密密麻麻的小字说明书，AI 自动提炼成 4 段好懂的核心信息，并可保存到药箱档案随时查看
        </text>

        <!-- 拍读前置风险提示条 -->
        <view class="leaflet-prewarn" data-testid="leaflet-prewarn">
          <text class="leaflet-prewarn-text">
            ⚠ 风险提示：AI 大白话提炼仅提供大概信息辅助阅读，可能存在识别误差或细节省略，实际用药一切以原版纸质药品说明书为准。
          </text>
        </view>

        <text class="sub-label">关联保存到家里药箱（选填）：</text>
        <view
          class="leaflet-target-slot xs-pressable"
          data-testid="open-leaflet-med-picker"
          @click="showLeafletMedPicker = true"
        >
          <template v-if="targetLeafletMed">
            <MedicineAvatar
              :image-url="targetLeafletMed.image_url"
              :category="targetLeafletMed.category"
              :pin-count="targetLeafletMed.photo_annotations?.length || 0"
              size="sm"
            />
            <view class="slot-info">
              <view class="slot-name-row">
                <text class="slot-name">{{ targetLeafletMed.name }}</text>
                <text
                  v-if="targetLeafletMed.has_leaflet_summary"
                  class="slot-has-badge"
                >
                  已有摘要
                </text>
              </view>
              <text class="slot-meta">
                📍 {{ targetLeafletMed.location }} · 余
                {{ formatQty(targetLeafletMed.available_qty) }}
                {{ targetLeafletMed.unit || "" }}
              </text>
            </view>
            <text class="slot-change">更换</text>
            <text
              class="slot-clear"
              @click.stop="targetLeafletMedId = null"
            >
              ×
            </text>
          </template>
          <template v-else>
            <view class="slot-info">
              <text class="slot-empty-title">不关联保存（仅临时查看）</text>
              <text class="slot-meta">
                点击从家里药箱中搜索或按实物图挑选要绑定的药品
              </text>
            </view>
            <text class="picker-trigger-action">去选择 ›</text>
          </template>
        </view>

        <view class="name-read-row">
          <input
            v-model="customLeafletMedName"
            class="ask-input"
            type="text"
            placeholder="或直接输入药名查白话用法参考"
          />
          <button
            class="btn-outline mini-op-btn"
            :disabled="readingLeaflet"
            @click="runLeafletPresetOrName()"
          >
            查摘要
          </button>
        </view>

        <button
          class="btn-primary full-btn xs-pressable"
          style="margin-top: 10px"
          :disabled="readingLeaflet"
          @click="chooseLeafletPhoto"
        >
          {{ readingLeaflet ? "正在拍读提炼..." : "拍照 / 从相册选择说明书图片" }}
        </button>

        <text class="sub-label" style="margin-top: 12px">
          无实拍图快速演示（一键生成 4 段白话摘要）：
        </text>
        <view class="preset-q-grid">
          <text
            v-for="item in MOCK_LEAFLET_PRESETS"
            :key="item.key"
            class="preset-q-chip xs-pressable"
            @click="runLeafletPresetOrName(item.key)"
          >
            {{ item.label }}
          </text>
        </view>
      </view>

      <view v-if="leafletResult" class="card leaflet-res-card xs-fade-up">
        <view class="res-head">
          <text class="leaflet-med-title">{{ leafletResult.medicine_name }}</text>
          <text class="mode-badge">
            {{
              leafletResult.mode === "pipeline"
                ? "实拍 OCR + AI"
                : leafletResult.mode === "deepseek"
                  ? "AI 参考生成"
                  : "科普示例"
            }}
          </text>
        </view>

        <view class="leaflet-res-caution">
          <text class="leaflet-res-caution-text">
            ⚠ 以下为 AI 辅助阅读概览，具体用量与禁忌请务必核对原版纸质说明书
          </text>
        </view>

        <view class="leaflet-cards">
          <view class="leaflet-block block-teal">
            <text class="block-label">治什么（适应症）</text>
            <text class="block-val">{{ leafletResult.summary.indications }}</text>
          </view>
          <view class="leaflet-block block-blue">
            <text class="block-label">怎么吃（用量与注意）</text>
            <text class="block-val">{{ leafletResult.summary.dosage }}</text>
          </view>
          <view class="leaflet-block block-red">
            <text class="block-label">谁不能吃（禁忌警告）</text>
            <text class="block-val">{{ leafletResult.summary.contraindications }}</text>
          </view>
          <view class="leaflet-block block-gray">
            <text class="block-label">怎么保存</text>
            <text class="block-val">{{ leafletResult.summary.storage }}</text>
          </view>
        </view>

        <!-- 专属说明书辅助阅读提醒 -->
        <MedicalDisclaimer variant="leaflet" />

        <view class="save-bar">
          <text v-if="leafletResult.saved_to_medicine" class="saved-tip">
            ✓ 已同步保存至该药品详情页，点击下方按钮可查看
          </text>
          <button
            v-else-if="targetLeafletMedId"
            class="btn-outline full-btn"
            :disabled="readingLeaflet"
            @click="saveCurrentLeafletToTarget"
          >
            保存这套白话摘要到对应药品详情页
          </button>
          <button
            v-if="leafletResult.saved_to_medicine && targetLeafletMedId"
            class="btn-primary full-btn"
            @click="goDetail(targetLeafletMedId)"
          >
            去查看该药品详情页 ›
          </button>
        </view>
      </view>
    </view>

    <!-- 关注用药人底部单选弹窗 -->
    <PatientPickerModal
      v-model:visible="showPatientPicker"
      v-model="selectedPatientId"
      :profiles="profiles"
    />

    <!-- 用药安全查：多选复选框选药弹窗 -->
    <MedicinePickerModal
      v-model:visible="showSafetyMedPicker"
      mode="multiple"
      :medicines="usableMedicines"
      :selected-ids="selectedMedIds"
      :max-select="6"
      title="勾选要同时服用的药品"
      subtitle="仅展示当前未过期且有可用余量的家庭在库药品（最多 6 种）"
      @confirm="onSafetyMedsConfirmed"
    />

    <!-- 拍读说明书：单选关联药箱药品弹窗 -->
    <MedicinePickerModal
      v-model:visible="showLeafletMedPicker"
      mode="single"
      :medicines="medicines"
      :selected-id="targetLeafletMedId"
      title="关联保存到家里药箱"
      subtitle="选择后可将本次提炼的大白话摘要保存到对应药品详情页"
      :allow-clear-option="true"
      :show-leaflet-filter="true"
      @confirm="onLeafletMedConfirmed"
    />

    <!-- 药箱体检简报弹窗 -->
    <view
      v-if="reportModalOpen && cabinetReport"
      class="modal-mask xs-mask-in"
      @click="reportModalOpen = false"
    >
      <view class="modal-card xs-pop-in" @click.stop>
        <view class="res-head">
          <text class="modal-title">药箱 AI 健康体检简报</text>
          <text class="score-pill">{{ cabinetReport.health_score }}%</text>
        </view>
        <text class="report-headline">{{ cabinetReport.headline }}</text>

        <view class="report-section">
          <text class="report-label">药箱现状</text>
          <text
            v-for="item in cabinetReport.highlights"
            :key="item"
            class="report-line"
          >
            • {{ item }}
          </text>
        </view>

        <view class="report-section">
          <text class="report-label">建议处理动作</text>
          <text
            v-for="item in cabinetReport.action_items"
            :key="item"
            class="report-line"
          >
            • {{ item }}
          </text>
        </view>

        <view class="report-section">
          <text class="report-label">补货规划参考</text>
          <text
            v-for="item in cabinetReport.restock_suggestions"
            :key="item"
            class="report-line"
          >
            • {{ item }}
          </text>
        </view>

        <MedicalDisclaimer variant="compact" />

        <button
          class="btn-primary full-btn"
          style="margin-top: 12px"
          @click="reportModalOpen = false"
        >
          知道了
        </button>
      </view>
    </view>
  </view>
</template>

<style scoped>
.ai-page {
  padding-bottom: 36px;
}

.ai-page.is-agent-shell {
  min-height: 0;
  height: 100vh;
  padding: 10px 12px 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  box-sizing: border-box;
}

/* #ifdef H5 */
.ai-page.is-agent-shell {
  height: calc(100vh - var(--window-top, 44px));
}
/* #endif */

.ai-header-dock {
  flex-shrink: 0;
}

.agent-context-strip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 2px 2px 8px;
}

.context-patient-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 10px;
  border-radius: 999px;
  background-color: #FFFFFF;
  border: 1px solid #D3E4DE;
  max-width: 60%;
  cursor: pointer;
}

.context-patient-name {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary-dark);
  white-space: nowrap;
}

.context-allergy-dot {
  font-size: 10px;
  font-weight: 700;
  color: #B91C1C;
  background-color: #FDECEC;
  padding: 1px 6px;
  border-radius: 999px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.context-brand-hint {
  font-size: 11px;
  font-weight: 600;
  color: var(--text-muted);
}

.context-ops {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.context-chip-btn {
  font-size: 11px;
  font-weight: 700;
  color: var(--color-primary-dark);
  background-color: #E7F4F0;
  padding: 4px 9px;
  border-radius: 999px;
  cursor: pointer;
}

.context-chip-btn.is-new {
  background-color: #FFFFFF;
  border: 1px solid #C8DDD7;
}

.agent-stage {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.gemini-scroll {
  flex: 1;
  height: 0;
  min-height: 0;
}

.gemini-scroll-inner {
  padding: 6px 2px 8px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.gemini-welcome {
  padding: 28px 6px 12px;
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
}

.welcome-orb {
  width: 52px;
  height: 52px;
  border-radius: 999px;
  background: linear-gradient(145deg, #0F766E 0%, #14B8A6 100%);
  display: flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 6px 18px rgba(15, 118, 110, 0.25);
  margin-bottom: 12px;
}

.welcome-spark {
  font-size: 24px;
  color: #FFFFFF;
  line-height: 1;
}

.welcome-greeting {
  font-size: 22px;
  font-weight: 800;
  color: var(--text-main);
  margin-bottom: 6px;
}

.welcome-sub {
  font-size: 13px;
  color: var(--text-secondary);
  line-height: 1.55;
  max-width: 310px;
  margin-bottom: 20px;
}

.gemini-starter-grid {
  width: 100%;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  text-align: left;
}

.starter-tile {
  background-color: #FFFFFF;
  border: 1px solid #DCE8E4;
  border-radius: 14px;
  padding: 11px 11px 12px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  box-shadow: 0 2px 8px rgba(17, 24, 22, 0.04);
  cursor: pointer;
}

.starter-tile-top {
  display: flex;
  align-items: center;
  gap: 5px;
}

.starter-tile-icon {
  font-size: 14px;
}

.starter-tile-tag {
  font-size: 11px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.starter-tile-text {
  font-size: 12px;
  color: var(--text-main);
  line-height: 1.45;
  font-weight: 600;
}

.gemini-thread {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.msg-row {
  display: flex;
  flex-direction: column;
}

.msg-row.is-user {
  align-items: flex-end;
}

.msg-row.is-ai {
  align-items: stretch;
}

.user-pill {
  max-width: 86%;
  background: linear-gradient(145deg, #0F766E 0%, #0D625B 100%);
  color: #FFFFFF;
  border-radius: 18px 18px 4px 18px;
  padding: 10px 14px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  box-shadow: 0 3px 10px rgba(15, 118, 110, 0.18);
}

.user-pill-text {
  font-size: 14px;
  line-height: 1.5;
  color: #FFFFFF;
}

.ai-turn-block {
  background-color: #FFFFFF;
  border: 1px solid #E1ECE8;
  border-radius: 16px;
  padding: 12px 13px;
  display: flex;
  flex-direction: column;
  gap: 9px;
  box-shadow: 0 2px 10px rgba(17, 24, 22, 0.04);
}

.ai-turn-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.ai-turn-brand {
  display: flex;
  align-items: center;
  gap: 5px;
}

.ai-turn-spark {
  font-size: 13px;
  color: var(--color-primary);
}

.ai-turn-name {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.ai-turn-text {
  font-size: 14px;
  line-height: 1.65;
  color: var(--text-main);
  white-space: pre-line;
}

.ai-thinking-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  border-radius: 12px;
  background-color: #F4FAF8;
  border: 1px solid #D5E8E2;
}

.ai-thinking-text {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-primary-dark);
}

.scroll-bottom-anchor {
  height: 4px;
}

.gemini-composer-dock {
  flex-shrink: 0;
  padding: 6px 0 calc(10px + env(safe-area-inset-bottom));
  display: flex;
  flex-direction: column;
  gap: 6px;
  background-color: var(--bg-page);
}

.gemini-composer-pill {
  background-color: #FFFFFF;
  border: 1.5px solid #C8DFD8;
  border-radius: 26px;
  padding: 6px 7px;
  display: flex;
  align-items: center;
  gap: 8px;
  box-shadow: 0 4px 16px rgba(10, 70, 65, 0.08);
}

.composer-photo-btn {
  width: 36px;
  height: 36px;
  border-radius: 999px;
  background-color: #EDF8F5;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  cursor: pointer;
}

.composer-photo-icon {
  font-size: 17px;
  line-height: 1;
}

.composer-input {
  flex: 1;
  min-width: 0;
  height: 36px;
  font-size: 14px;
  color: var(--text-main);
  background-color: transparent;
}

.composer-send-btn {
  margin: 0;
  height: 36px;
  line-height: 36px;
  padding: 0 16px;
  border-radius: 999px;
  background-color: var(--color-primary);
  color: #FFFFFF;
  font-size: 13px;
  font-weight: 700;
  flex-shrink: 0;
}

.composer-send-btn[disabled] {
  opacity: 0.65;
}

.composer-micro-disclaimer {
  text-align: center;
  font-size: 10px;
  color: var(--text-muted);
  cursor: pointer;
}

.top-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}

.back-link {
  font-size: 13px;
  font-weight: 700;
  color: var(--color-primary-dark);
  cursor: pointer;
}

.top-caption {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
}

.top-tag {
  font-size: 11px;
  font-weight: 600;
  color: var(--color-primary);
  background-color: var(--color-primary-soft);
  padding: 2px 8px;
  border-radius: 999px;
}

.ai-tabs {
  display: flex;
  background-color: #E8F0ED;
  border-radius: 10px;
  padding: 4px;
  gap: 4px;
  margin-bottom: 10px;
}

.ai-tab {
  flex: 1;
  height: 36px;
  display: flex;
  align-items: center;
  justify-content: center;
  line-height: 1.2;
  text-align: center;
  border-radius: 8px;
  font-size: 13px;
  font-weight: 600;
  color: var(--text-secondary);
  cursor: pointer;
}

.ai-tab.is-active {
  background-color: #FFFFFF;
  color: var(--color-primary-dark);
  box-shadow: 0 1px 4px rgba(17, 24, 22, 0.08);
}

.patient-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 10px 12px;
  margin-bottom: 10px;
  cursor: pointer;
}

.patient-bar-left {
  flex: 1;
  min-width: 0;
}

.patient-bar-head {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 3px;
}

.patient-bar-label {
  font-size: 11px;
  font-weight: 600;
  color: var(--text-muted);
}

.patient-bar-age {
  font-size: 10px;
  font-weight: 700;
  color: var(--color-primary-dark);
  background-color: var(--color-primary-soft);
  padding: 1px 6px;
  border-radius: 999px;
}

.patient-bar-main {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}

.patient-bar-name {
  font-size: 14px;
  font-weight: 700;
  color: var(--text-main);
}

.patient-bar-allergy {
  font-size: 11px;
  font-weight: 700;
  color: #B91C1C;
  background-color: #FDECEC;
  padding: 1px 7px;
  border-radius: 6px;
}

.patient-bar-chronic {
  font-size: 11px;
  font-weight: 600;
  color: #B45309;
  background-color: #FEF3C7;
  padding: 1px 7px;
  border-radius: 6px;
}

.patient-bar-hint {
  font-size: 11px;
  color: var(--text-secondary);
}

.patient-switch-btn {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary);
  background-color: #EDF8F5;
  padding: 5px 10px;
  border-radius: 999px;
  flex-shrink: 0;
}

.quick-q-card,
.section-card,
.safety-res-card,
.leaflet-res-card {
  margin-bottom: 10px;
}

.sub-label {
  display: block;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
  margin-bottom: 6px;
}

.q-head-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}

.report-link {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary);
  cursor: pointer;
}

.preset-q-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.preset-q-chip {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-primary-dark);
  background-color: var(--color-primary-soft);
  padding: 5px 10px;
  border-radius: 8px;
  cursor: pointer;
}

.chat-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-bottom: 10px;
}

.chat-bubble {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.chat-bubble.is-user {
  background-color: #EDF7F5;
  border-color: #C2DED9;
}

.bubble-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.bubble-role {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.mode-badge {
  font-size: 10px;
  font-weight: 600;
  color: var(--text-muted);
  background-color: #EEF3F1;
  padding: 2px 7px;
  border-radius: 999px;
}

.bubble-text {
  font-size: 13px;
  line-height: 1.6;
  color: var(--text-main);
  white-space: pre-line;
}

.doctor-alert {
  background-color: var(--status-urgent-bg);
  border: 1px solid #F2B8B5;
  border-radius: 8px;
  padding: 7px 10px;
}

.doctor-alert-text {
  font-size: 12px;
  font-weight: 700;
  color: var(--status-urgent);
}

.safety-alert-box {
  background-color: #FFFBF2;
  border: 1px solid #F2D3A0;
  border-radius: 8px;
  padding: 7px 10px;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.safety-alert-line {
  font-size: 12px;
  font-weight: 600;
  color: var(--status-warning);
}

.ref-section {
  border-top: 1px solid #EEF3F1;
  padding-top: 8px;
}

.ref-title {
  display: block;
  font-size: 11px;
  font-weight: 600;
  color: var(--text-muted);
  margin-bottom: 6px;
}

.ref-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.ref-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  background-color: #F7FAF9;
  border: 1px solid #DCE8E4;
  border-radius: 8px;
  padding: 8px 10px;
  cursor: pointer;
}

.ref-left {
  display: flex;
  align-items: center;
  gap: 8px;
  flex: 1;
  min-width: 0;
}

.ref-info {
  flex: 1;
  min-width: 0;
}

.ref-name {
  display: block;
  font-size: 13px;
  font-weight: 700;
  color: var(--text-main);
}

.ref-sub {
  display: block;
  font-size: 11px;
  color: var(--text-secondary);
}

.ref-go {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary);
  flex-shrink: 0;
}

.ask-box {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
}

.ask-photo-btn {
  width: 38px;
  height: 38px;
  border-radius: 8px;
  background-color: #EDF8F5;
  border: 1px solid #C2DFD7;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  cursor: pointer;
}

.ask-photo-icon {
  font-size: 17px;
  line-height: 1;
}

.pending-photos-tray {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 8px 10px;
  border-radius: 14px;
  background-color: #FFFFFF;
  border: 1px solid #C5DFD8;
  box-shadow: 0 2px 10px rgba(10, 70, 65, 0.06);
}

.pending-tray-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.pending-tray-title {
  font-size: 11px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.pending-photos-scroll {
  width: 100%;
  white-space: nowrap;
}

.pending-photos-row {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 2px 0;
}

.pending-thumb-item {
  position: relative;
  width: 58px;
  height: 58px;
  border-radius: 10px;
  overflow: hidden;
  border: 1px solid #C2DCD5;
  flex-shrink: 0;
}

.pending-thumb-img {
  width: 100%;
  height: 100%;
  display: block;
}

.pending-thumb-tag {
  position: absolute;
  left: 3px;
  bottom: 3px;
  font-size: 9px;
  font-weight: 700;
  color: #FFFFFF;
  background-color: rgba(17, 24, 22, 0.68);
  padding: 1px 4px;
  border-radius: 999px;
  line-height: 1.2;
}

.pending-thumb-del {
  position: absolute;
  right: 3px;
  top: 3px;
  width: 18px;
  height: 18px;
  line-height: 16px;
  text-align: center;
  border-radius: 999px;
  background-color: rgba(166, 27, 27, 0.88);
  color: #FFFFFF;
  font-size: 12px;
  font-weight: 700;
  cursor: pointer;
}

.pending-add-more {
  width: 58px;
  height: 58px;
  border-radius: 10px;
  border: 1.5px dashed #9AC9BE;
  background-color: #F4FAF8;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  cursor: pointer;
}

.pending-add-plus {
  font-size: 18px;
  font-weight: 700;
  color: var(--color-primary);
  line-height: 1.1;
}

.pending-add-text {
  font-size: 10px;
  font-weight: 600;
  color: var(--color-primary-dark);
}

.pending-photo-remove {
  font-size: 12px;
  font-weight: 600;
  color: var(--status-urgent);
  padding: 2px 6px;
  flex-shrink: 0;
  cursor: pointer;
}

.trace-bar {
  background-color: #F2F7F5;
  border: 1px solid #DCE9E4;
  border-radius: 8px;
  padding: 6px 9px;
  cursor: pointer;
}

.trace-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.trace-head-text {
  font-size: 11px;
  font-weight: 600;
  color: var(--color-primary-dark);
  flex: 1;
  min-width: 0;
}

.trace-toggle {
  font-size: 11px;
  font-weight: 700;
  color: var(--color-primary);
  flex-shrink: 0;
}

.trace-detail-list {
  margin-top: 5px;
  padding-top: 5px;
  border-top: 1px dashed #CEE0DA;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.trace-detail-line {
  font-size: 11px;
  color: var(--text-secondary);
  line-height: 1.45;
}

.user-msg-photo {
  width: 140px;
  height: 105px;
  border-radius: 8px;
  border: 1px solid #B7D8D0;
}

.user-photo-grid {
  display: grid;
  grid-template-columns: repeat(3, 66px);
  gap: 5px;
}

.user-photo-cell {
  position: relative;
  width: 66px;
  height: 66px;
  border-radius: 8px;
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.35);
  cursor: pointer;
}

.user-photo-thumb {
  width: 100%;
  height: 100%;
  display: block;
}

.user-photo-idx {
  position: absolute;
  left: 3px;
  bottom: 3px;
  font-size: 9px;
  font-weight: 700;
  color: #FFFFFF;
  background-color: rgba(17, 24, 22, 0.65);
  padding: 1px 4px;
  border-radius: 999px;
  line-height: 1.2;
}

.action-cards-stack,
.nav-links-stack {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.nav-shortcut-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 9px 11px;
  border-radius: 10px;
  background-color: #EEF6FB;
  border: 1px solid #C5DFEF;
  cursor: pointer;
}

.nav-shortcut-left {
  flex: 1;
  min-width: 0;
}

.nav-shortcut-title {
  display: block;
  font-size: 13px;
  font-weight: 700;
  color: #164E63;
}

.nav-shortcut-sub {
  display: block;
  font-size: 11px;
  color: #3E6C7F;
}

.nav-shortcut-go {
  font-size: 12px;
  font-weight: 700;
  color: #0E7490;
  flex-shrink: 0;
}

.ask-input {
  flex: 1;
  height: 38px;
  background-color: #F9FBFA;
  border: 1px solid var(--border-line);
  border-radius: 8px;
  padding: 0 10px;
  font-size: 13px;
}

.ask-btn {
  height: 38px;
  line-height: 38px;
  font-size: 13px;
  padding: 0 14px;
  flex-shrink: 0;
}

.section-title {
  display: block;
  font-size: 15px;
  font-weight: 700;
  color: var(--text-main);
  margin-bottom: 4px;
}

.section-sub {
  display: block;
  font-size: 12px;
  color: var(--text-secondary);
  margin-bottom: 10px;
}

.picker-trigger-box {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 11px 12px;
  border-radius: 10px;
  background-color: #F3F9F7;
  border: 1px solid #C6E2DA;
  margin-bottom: 8px;
  cursor: pointer;
}

.picker-trigger-title {
  display: block;
  font-size: 13px;
  font-weight: 700;
  color: var(--text-main);
}

.picker-trigger-sub {
  display: block;
  font-size: 11px;
  color: var(--text-secondary);
  margin-top: 2px;
}

.picker-trigger-action {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary);
  flex-shrink: 0;
}

.quick-import-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 12px;
  border-radius: 8px;
  background-color: #EEF6FB;
  border: 1px solid #C5DFEF;
  margin-bottom: 10px;
  cursor: pointer;
}

.quick-import-text {
  font-size: 12px;
  font-weight: 600;
  color: #1D4E6E;
}

.quick-import-action {
  font-size: 11px;
  font-weight: 700;
  color: #0F5C8C;
  flex-shrink: 0;
}

.selected-tray {
  margin-bottom: 12px;
}

.tray-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 6px;
}

.tray-title {
  font-size: 12px;
  font-weight: 700;
  color: var(--text-secondary);
}

.tray-clear {
  font-size: 11px;
  font-weight: 600;
  color: var(--text-muted);
  cursor: pointer;
}

.tray-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.tray-item {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 8px 10px;
  border-radius: 9px;
  background-color: #F7FAF9;
  border: 1px solid #DCE8E4;
}

.tray-info {
  flex: 1;
  min-width: 0;
}

.tray-name {
  display: block;
  font-size: 13px;
  font-weight: 700;
  color: var(--text-main);
}

.tray-meta {
  display: block;
  font-size: 11px;
  color: var(--text-secondary);
  margin-top: 1px;
}

.tray-remove {
  width: 24px;
  height: 24px;
  line-height: 22px;
  text-align: center;
  border-radius: 999px;
  background-color: #E8F0ED;
  color: var(--text-secondary);
  font-size: 15px;
  font-weight: 700;
  flex-shrink: 0;
  cursor: pointer;
}

.tray-empty {
  padding: 12px 10px;
  border-radius: 8px;
  border: 1px dashed #D1DFDA;
  background-color: #FAFCFB;
  margin-bottom: 12px;
  text-align: center;
}

.tray-empty-text {
  font-size: 12px;
  color: var(--text-muted);
}

.leaflet-prewarn {
  background-color: #FFF8EC;
  border: 1px solid #F2C98A;
  border-radius: 8px;
  padding: 8px 10px;
  margin-bottom: 10px;
}

.leaflet-prewarn-text {
  display: block;
  font-size: 11px;
  line-height: 1.5;
  font-weight: 600;
  color: #854D0E;
}

.leaflet-target-slot {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border-radius: 10px;
  background-color: #F4F9F7;
  border: 1px solid #CCE2DB;
  margin-bottom: 10px;
  cursor: pointer;
}

.slot-info {
  flex: 1;
  min-width: 0;
}

.slot-name-row {
  display: flex;
  align-items: center;
  gap: 6px;
}

.slot-name {
  font-size: 13px;
  font-weight: 700;
  color: var(--text-main);
}

.slot-has-badge {
  font-size: 10px;
  font-weight: 700;
  color: #0F766E;
  background-color: #DDF3EE;
  padding: 1px 6px;
  border-radius: 999px;
}

.slot-empty-title {
  display: block;
  font-size: 13px;
  font-weight: 600;
  color: var(--text-main);
}

.slot-meta {
  display: block;
  font-size: 11px;
  color: var(--text-secondary);
  margin-top: 2px;
}

.slot-change {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary);
  flex-shrink: 0;
}

.slot-clear {
  width: 22px;
  height: 22px;
  line-height: 20px;
  text-align: center;
  border-radius: 999px;
  background-color: #E3ECE8;
  color: var(--text-secondary);
  font-size: 14px;
  font-weight: 700;
  flex-shrink: 0;
}

.full-btn {
  width: 100%;
  height: 40px;
  line-height: 40px;
  font-size: 13px;
}

.res-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 8px;
}

.risk-pill {
  font-size: 12px;
  font-weight: 700;
  padding: 3px 10px;
  border-radius: 999px;
}

.pill-safe {
  color: var(--status-safe);
  background-color: var(--status-safe-bg);
}

.pill-caution {
  color: var(--status-warning);
  background-color: var(--status-warning-bg);
}

.pill-danger {
  color: var(--status-urgent);
  background-color: var(--status-urgent-bg);
}

.res-patient {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
}

.res-summary {
  display: block;
  font-size: 13px;
  font-weight: 600;
  color: var(--text-main);
  margin-bottom: 10px;
}

.finding-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.finding-item {
  border-radius: 8px;
  padding: 9px 10px;
  border-left: 4px solid var(--border-line);
  background-color: #F8FAF9;
}

.finding-item.sev-danger {
  border-left-color: var(--status-urgent);
  background-color: #FDF2F2;
}

.finding-item.sev-warning {
  border-left-color: var(--status-warning);
  background-color: #FFFBF2;
}

.finding-item.sev-info {
  border-left-color: var(--color-primary);
}

.finding-title {
  display: block;
  font-size: 13px;
  font-weight: 700;
  color: var(--text-main);
  margin-bottom: 2px;
}

.finding-detail {
  display: block;
  font-size: 12px;
  color: var(--text-secondary);
  line-height: 1.5;
}

.name-read-row {
  display: flex;
  gap: 8px;
  align-items: center;
}

.mini-op-btn {
  height: 38px;
  line-height: 36px;
  font-size: 12px;
  padding: 0 12px;
  flex-shrink: 0;
}

.leaflet-med-title {
  font-size: 16px;
  font-weight: 700;
  color: var(--color-primary-dark);
}

.leaflet-res-caution {
  background-color: #FEF3C7;
  border-radius: 8px;
  padding: 6px 10px;
  margin-bottom: 8px;
}

.leaflet-res-caution-text {
  font-size: 11px;
  font-weight: 700;
  color: #92400E;
}

.leaflet-cards {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.leaflet-block {
  border-radius: 10px;
  padding: 10px 12px;
}

.block-teal {
  background-color: #EEF7F5;
}

.block-blue {
  background-color: #EFF5FB;
}

.block-red {
  background-color: #FDF2F2;
}

.block-gray {
  background-color: #F5F7F6;
}

.block-label {
  display: block;
  font-size: 12px;
  font-weight: 700;
  color: var(--text-main);
  margin-bottom: 3px;
}

.block-val {
  display: block;
  font-size: 13px;
  line-height: 1.55;
  color: var(--text-secondary);
}

.save-bar {
  margin-top: 10px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.saved-tip {
  font-size: 12px;
  font-weight: 600;
  color: var(--status-safe);
}

.modal-mask {
  position: fixed;
  top: 0;
  right: 0;
  bottom: 0;
  left: 0;
  z-index: 1100;
  background-color: rgba(17, 24, 22, 0.56);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
}

.modal-card {
  width: 100%;
  max-width: 440px;
  max-height: 86vh;
  overflow-y: auto;
  background-color: #FFFFFF;
  border-radius: 14px;
  padding: 18px;
  box-shadow: 0 12px 32px rgba(17, 24, 22, 0.18);
}

.modal-title {
  font-size: 17px;
  font-weight: 700;
  color: var(--text-main);
}

.score-pill {
  font-size: 14px;
  font-weight: 800;
  color: var(--color-primary-dark);
  background-color: var(--color-primary-soft);
  padding: 3px 10px;
  border-radius: 999px;
}

.report-headline {
  display: block;
  font-size: 13px;
  font-weight: 600;
  color: var(--text-main);
  margin-bottom: 10px;
}

.report-section {
  background-color: #F7FAF9;
  border-radius: 8px;
  padding: 9px 10px;
  margin-bottom: 8px;
}

.report-label {
  display: block;
  font-size: 12px;
  font-weight: 700;
  color: var(--color-primary-dark);
  margin-bottom: 4px;
}

.report-line {
  display: block;
  font-size: 12px;
  color: var(--text-secondary);
  line-height: 1.5;
  margin-bottom: 2px;
}

.is-care-mode .ai-tab {
  font-size: 16px;
  height: 44px;
  padding: 0 4px;
}

.is-care-mode .sub-label,
.is-care-mode .preset-q-chip,
.is-care-mode .patient-switch-btn,
.is-care-mode .picker-trigger-action {
  font-size: 15px;
}

.is-care-mode .patient-bar-name,
.is-care-mode .picker-trigger-title,
.is-care-mode .tray-name,
.is-care-mode .slot-name,
.is-care-mode .slot-empty-title {
  font-size: 17px;
}

.is-care-mode .bubble-text,
.is-care-mode .ai-turn-text,
.is-care-mode .user-pill-text,
.is-care-mode .res-summary,
.is-care-mode .finding-detail,
.is-care-mode .leaflet-val,
.is-care-mode .report-line {
  font-size: 16px;
  line-height: 1.65;
}

.is-care-mode .starter-tile-text,
.is-care-mode .composer-input {
  font-size: 15px;
}

.is-care-mode .section-title,
.is-care-mode .finding-title,
.is-care-mode .ref-name,
.is-care-mode .modal-title {
  font-size: 18px;
}

.is-care-mode .ask-btn,
.is-care-mode .full-btn {
  height: 46px;
  line-height: 46px;
  font-size: 16px;
}
</style>
