<script setup lang="ts">
import { computed, ref } from "vue";
import { onLoad, onShow } from "@dcloudio/uni-app";
import {
  aiCabinetReportApi,
  aiChatApi,
  aiReadLeafletApi,
  aiSafetyCheckApi,
} from "@/api/ai";
import { listHealthProfilesApi } from "@/api/healthProfile";
import { listMedicinesApi } from "@/api/medicine";
import type {
  AiCabinetReportResponse,
  AiChatResponse,
  AiReadLeafletResponse,
  AiReferencedMedicine,
  AiSafetyCheckResponse,
  HealthProfileOut,
  MedicineListItem,
} from "@/api/types";
import MedicalDisclaimer from "@/components/MedicalDisclaimer.vue";
import { useUiStore } from "@/stores/ui";
import { useUserStore } from "@/stores/user";
import { formatQty } from "@/utils/format";
import { compressImageToBase64 } from "@/utils/image";

const userStore = useUserStore();
const uiStore = useUiStore();

type AiTab = "chat" | "safety" | "leaflet";

interface ChatBubble {
  id: number;
  role: "user" | "assistant";
  content: string;
  referencedMedicines?: AiReferencedMedicine[];
  safetyAlerts?: string[];
  needDoctor?: boolean;
  mode?: string;
}

const STARTER_QUESTIONS = [
  "小孩发烧家里有哪些可用药？",
  "成人感冒头痛吃哪个好？",
  "拉肚子药箱里哪个先吃？",
  "本周有哪些过期或临期药要处理？",
];

const MOCK_LEAFLET_PRESETS = [
  { label: "布洛芬缓释胶囊说明书", key: "布洛芬" },
  { label: "阿莫西林胶囊说明书", key: "阿莫西林" },
  { label: "玻璃酸钠滴眼液说明书", key: "滴眼液" },
];

const ready = ref(false);
const activeTab = ref<AiTab>("chat");
const profiles = ref<HealthProfileOut[]>([]);
const medicines = ref<MedicineListItem[]>([]);
const selectedPatientId = ref<number | null>(null);

// Tab 1: Chat RAG + Briefing Report
const chatInput = ref("");
const asking = ref(false);
const chatList = ref<ChatBubble[]>([
  {
    id: 1,
    role: "assistant",
    content:
      "您好！我是箱守 AI 药箱助手。我会严格结合您家庭药箱当前「未过期在库库存」和「成员健康档案」回答问题，避免推荐家里没有或已过期的药。",
  },
]);
let nextBubbleId = 2;

const loadingReport = ref(false);
const reportModalOpen = ref(false);
const cabinetReport = ref<AiCabinetReportResponse | null>(null);

// Tab 2: Safety Check
const selectedMedIds = ref<number[]>([]);
const checkingSafety = ref(false);
const safetyResult = ref<AiSafetyCheckResponse | null>(null);

// Tab 3: Leaflet Reader
const targetLeafletMedId = ref<number | null>(null);
const saveLeafletToMed = ref(true);
const readingLeaflet = ref(false);
const leafletResult = ref<AiReadLeafletResponse | null>(null);
const customLeafletMedName = ref("");

const usableMedicines = computed(() =>
  medicines.value.filter((m) => m.available_qty > 0),
);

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
  ready.value = true;
  try {
    const [hpList, medList] = await Promise.all([
      listHealthProfilesApi().catch(() => [] as HealthProfileOut[]),
      listMedicinesApi({}).catch(() => [] as MedicineListItem[]),
    ]);
    profiles.value = hpList;
    medicines.value = medList;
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

function goBack(): void {
  uni.navigateBack({
    fail: () => {
      uni.reLaunch({ url: "/pages/home/index" });
    },
  });
}

async function sendQuestion(presetText?: string): Promise<void> {
  const q = (presetText ?? chatInput.value).trim();
  if (!q) {
    uni.showToast({ title: "请输入您的用药或药箱问题", icon: "none" });
    return;
  }
  if (!presetText) {
    chatInput.value = "";
  }

  chatList.value.push({
    id: nextBubbleId++,
    role: "user",
    content: q,
  });

  const history = chatList.value
    .slice(-5, -1)
    .map((m) => ({ role: m.role, content: m.content }));

  asking.value = true;
  try {
    const res: AiChatResponse = await aiChatApi({
      question: q,
      patient_profile_id: selectedPatientId.value,
      history,
    });
    chatList.value.push({
      id: nextBubbleId++,
      role: "assistant",
      content: res.answer,
      referencedMedicines: res.referenced_medicines,
      safetyAlerts: res.safety_alerts,
      needDoctor: res.need_doctor,
      mode: res.mode,
    });
  } catch {
    chatList.value.push({
      id: nextBubbleId++,
      role: "assistant",
      content: "暂时未能连接到 AI 服务，请稍后重试或直接查看药箱列表。",
    });
  } finally {
    asking.value = false;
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

function toggleMedSelection(medId: number): void {
  const idx = selectedMedIds.value.indexOf(medId);
  if (idx >= 0) {
    selectedMedIds.value.splice(idx, 1);
  } else {
    if (selectedMedIds.value.length >= 6) {
      uni.showToast({ title: "单次最多同时核查 6 种药品", icon: "none" });
      return;
    }
    selectedMedIds.value.push(medId);
  }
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
    medicines.value.find((m) => m.id === targetLeafletMedId.value)?.name ||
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
    medicines.value.find((m) => m.id === targetLeafletMedId.value)?.name ||
    null;
  readingLeaflet.value = true;
  try {
    leafletResult.value = await aiReadLeafletApi({
      medicine_id: targetLeafletMedId.value,
      medicine_name: medName,
      save_to_medicine: true,
      mock_sample: medName,
    });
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
    :class="{ 'is-care-mode': uiStore.careMode }"
  >
    <view class="top-bar" @click="goBack">
      <text class="back-link">‹ 返回首页</text>
      <text class="top-tag">千问视觉 + DeepSeek 协同</text>
    </view>

    <!-- 医疗免责声明卡片 -->
    <view style="margin-bottom: 10px">
      <MedicalDisclaimer variant="card" />
    </view>

    <!-- 三合一功能标签页 -->
    <view class="ai-tabs xs-fade-up">
      <view
        class="ai-tab"
        :class="{ 'is-active': activeTab === 'chat' }"
        @click="switchTab('chat')"
      >
        <text>智能问药</text>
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

    <!-- 用药人健康档案绑定（智能问药 & 安全查共用） -->
    <view
      v-if="activeTab !== 'leaflet' && profiles.length > 0"
      class="card patient-card xs-fade-up"
    >
      <text class="sub-label">当前关注用药人（自动联动过敏史与人群禁忌）</text>
      <scroll-view class="chip-scroll" scroll-x :show-scrollbar="false">
        <view class="chip-row">
          <text
            class="select-chip"
            :class="{ 'is-active': selectedPatientId === null }"
            @click="selectedPatientId = null"
          >
            全家通用
          </text>
          <text
            v-for="hp in profiles"
            :key="hp.id"
            class="select-chip"
            :class="{ 'is-active': selectedPatientId === hp.id }"
            @click="selectedPatientId = hp.id"
          >
            {{ hp.name }}{{ hp.allergies.length > 0 ? " (含过敏史)" : "" }}
          </text>
        </view>
      </scroll-view>
    </view>

    <!-- ==================== Tab 1: 智能问药 ==================== -->
    <view v-if="activeTab === 'chat'" class="tab-body xs-fade-up">
      <view class="card quick-q-card">
        <view class="q-head-row">
          <text class="sub-label" style="margin-bottom: 0">快捷问一问</text>
          <text
            class="report-link xs-pressable"
            @click="openCabinetReport"
          >
            {{ loadingReport ? "生成中..." : "生成药箱体检简报 ›" }}
          </text>
        </view>
        <view class="preset-q-grid">
          <text
            v-for="q in STARTER_QUESTIONS"
            :key="q"
            class="preset-q-chip xs-pressable"
            @click="sendQuestion(q)"
          >
            {{ q }}
          </text>
        </view>
      </view>

      <!-- 对话记录 -->
      <view class="chat-list">
        <view
          v-for="msg in chatList"
          :key="msg.id"
          class="chat-bubble card"
          :class="msg.role === 'user' ? 'is-user' : 'is-ai'"
        >
          <view class="bubble-head">
            <text class="bubble-role">
              {{ msg.role === "user" ? "我" : "箱守 AI 药箱助手" }}
            </text>
            <text v-if="msg.mode" class="mode-badge">
              {{ msg.mode === "deepseek" ? "DeepSeek 在线" : "本地规则演示" }}
            </text>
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

          <text class="bubble-text">{{ msg.content }}</text>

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
                <view>
                  <text class="ref-name">{{ refMed.name }}</text>
                  <text class="ref-sub">
                    {{ refMed.location }} · 余 {{ formatQty(refMed.available_qty) }}
                    {{ refMed.unit || "" }}
                  </text>
                </view>
                <text class="ref-go">详情 ›</text>
              </view>
            </view>
          </view>
        </view>
      </view>

      <!-- 提问输入框 -->
      <view class="card ask-box">
        <input
          v-model="chatInput"
          class="ask-input"
          type="text"
          placeholder="输入症状或想查的药，如：大人拉肚子药箱有啥药"
          @confirm="sendQuestion()"
        />
        <button
          class="btn-primary ask-btn xs-pressable"
          :disabled="asking"
          @click="sendQuestion()"
        >
          {{ asking ? "思考中" : "提问" }}
        </button>
      </view>
    </view>

    <!-- ==================== Tab 2: 用药安全查 ==================== -->
    <view v-else-if="activeTab === 'safety'" class="tab-body xs-fade-up">
      <view class="card section-card">
        <text class="section-title">选择要同时服用/取用的药品（1~6 种）</text>
        <text class="section-sub">
          系统将结合成分规则、过敏史与儿童/慢病档案自动核查重复成分与禁忌风险
        </text>

        <view class="med-chip-grid">
          <text
            v-for="med in usableMedicines"
            :key="med.id"
            class="med-pick-chip xs-pressable"
            :class="{ 'is-picked': selectedMedIds.includes(med.id) }"
            @click="toggleMedSelection(med.id)"
          >
            {{ med.name }}
          </text>
        </view>

        <button
          class="btn-primary full-btn xs-pressable"
          :disabled="checkingSafety || selectedMedIds.length === 0"
          @click="runSafetyCheck"
        >
          {{ checkingSafety ? "正在核查冲突..." : `一键安全核查（已选 ${selectedMedIds.length} 种）` }}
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

        <text class="sub-label">关联保存到家里药箱（选填）：</text>
        <scroll-view class="chip-scroll" scroll-x :show-scrollbar="false" style="margin-bottom: 10px">
          <view class="chip-row">
            <text
              class="select-chip"
              :class="{ 'is-active': targetLeafletMedId === null }"
              @click="targetLeafletMedId = null"
            >
              不关联保存
            </text>
            <text
              v-for="med in medicines"
              :key="med.id"
              class="select-chip"
              :class="{ 'is-active': targetLeafletMedId === med.id }"
              @click="targetLeafletMedId = med.id"
            >
              {{ med.name }}
            </text>
          </view>
        </scroll-view>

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

.top-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
  cursor: pointer;
}

.back-link {
  font-size: 13px;
  font-weight: 700;
  color: var(--color-primary-dark);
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

.patient-card,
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

.chip-scroll {
  width: 100%;
  white-space: nowrap;
  padding-bottom: 2px;
}

.chip-row {
  display: inline-flex;
  flex-wrap: nowrap;
  gap: 8px;
}

.select-chip {
  display: inline-block;
  flex-shrink: 0;
  white-space: nowrap;
  padding: 5px 12px;
  border-radius: 999px;
  background-color: #F4F7F6;
  border: 1px solid #D9E4E0;
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
  cursor: pointer;
}

.select-chip.is-active {
  background-color: var(--color-primary);
  border-color: var(--color-primary);
  color: #FFFFFF;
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
  background-color: #F7FAF9;
  border: 1px solid #DCE8E4;
  border-radius: 8px;
  padding: 8px 10px;
  cursor: pointer;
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
}

.ask-box {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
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

.med-chip-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  margin-bottom: 12px;
}

.med-pick-chip {
  font-size: 12px;
  font-weight: 600;
  padding: 6px 11px;
  border-radius: 8px;
  background-color: #F4F7F6;
  border: 1px solid #D9E4E0;
  color: var(--text-secondary);
  cursor: pointer;
}

.med-pick-chip.is-picked {
  background-color: var(--color-primary);
  border-color: var(--color-primary);
  color: #FFFFFF;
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
.is-care-mode .select-chip,
.is-care-mode .preset-q-chip {
  font-size: 15px;
}

.is-care-mode .bubble-text,
.is-care-mode .res-summary,
.is-care-mode .finding-detail,
.is-care-mode .leaflet-val,
.is-care-mode .report-line {
  font-size: 16px;
  line-height: 1.65;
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
