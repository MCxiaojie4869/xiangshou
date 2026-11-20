import { defineStore } from "pinia";
import {
  getDashboardApi,
  getRestockListApi,
  listMedicinesApi,
} from "@/api/medicine";
import type {
  DashboardStatsOut,
  MedicineListItem,
  RestockItemOut,
} from "@/api/types";

export const useMedicineStore = defineStore("medicine", {
  state: () => ({
    dashboard: null as DashboardStatsOut | null,
    medicines: [] as MedicineListItem[],
    restockList: [] as RestockItemOut[],
    loading: false,
    keyword: "",
    category: "",
    location: "",
    targetGroup: "",
    statusFilter: "",
  }),

  getters: {
    hasActiveFilters: (state) =>
      Boolean(
        state.keyword ||
          state.category ||
          state.location ||
          state.targetGroup ||
          state.statusFilter,
      ),
  },

  actions: {
    async fetchDashboard(): Promise<DashboardStatsOut> {
      const data = await getDashboardApi();
      this.dashboard = data;
      return data;
    },

    async fetchMedicines(): Promise<MedicineListItem[]> {
      this.loading = true;
      try {
        const list = await listMedicinesApi({
          keyword: this.keyword || undefined,
          category: this.category || undefined,
          location: this.location || undefined,
          target_group: this.targetGroup || undefined,
          status: this.statusFilter || undefined,
        });
        this.medicines = list;
        return list;
      } finally {
        this.loading = false;
      }
    },

    async fetchRestockList(): Promise<RestockItemOut[]> {
      const list = await getRestockListApi();
      this.restockList = list;
      return list;
    },

    async refreshHome(): Promise<void> {
      this.loading = true;
      try {
        const [dash, list] = await Promise.all([
          getDashboardApi(),
          listMedicinesApi({
            keyword: this.keyword || undefined,
            category: this.category || undefined,
            location: this.location || undefined,
            target_group: this.targetGroup || undefined,
            status: this.statusFilter || undefined,
          }),
        ]);
        this.dashboard = dash;
        this.medicines = list;
      } finally {
        this.loading = false;
      }
    },

    resetFilters(): void {
      this.keyword = "";
      this.category = "";
      this.location = "";
      this.targetGroup = "";
      this.statusFilter = "";
    },

    clearState(): void {
      this.dashboard = null;
      this.medicines = [];
      this.restockList = [];
      this.loading = false;
      this.resetFilters();
    },
  },
});
