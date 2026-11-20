import { defineStore } from "pinia";
import { getMeApi, loginApi, registerApi } from "@/api/auth";
import { getFamilyApi, joinFamilyApi, updateFamilyApi } from "@/api/family";
import {
  clearAuthStorage,
  TOKEN_STORAGE_KEY,
  USER_STORAGE_KEY,
} from "@/api/request";
import type {
  FamilyDetailOut,
  LoginPayload,
  RegisterPayload,
  TokenResponse,
  UserOut,
} from "@/api/types";

export const useUserStore = defineStore("user", {
  state: () => ({
    token: "" as string,
    user: null as UserOut | null,
    family: null as FamilyDetailOut | null,
  }),

  getters: {
    isLoggedIn: (state) => Boolean(state.token),
    isAdmin: (state) => state.user?.role === "admin",
  },

  actions: {
    hydrate(): void {
      try {
        const savedToken = uni.getStorageSync(TOKEN_STORAGE_KEY) as string | undefined;
        const savedUser = uni.getStorageSync(USER_STORAGE_KEY) as string | undefined;
        this.token = savedToken || "";
        this.user = savedUser ? (JSON.parse(savedUser) as UserOut) : null;
      } catch {
        this.token = "";
        this.user = null;
      }
    },

    setSession(res: TokenResponse): void {
      this.token = res.access_token;
      this.user = res.user;
      uni.setStorageSync(TOKEN_STORAGE_KEY, res.access_token);
      uni.setStorageSync(USER_STORAGE_KEY, JSON.stringify(res.user));
    },

    async login(payload: LoginPayload): Promise<TokenResponse> {
      const res = await loginApi(payload);
      this.setSession(res);
      return res;
    },

    async register(payload: RegisterPayload): Promise<TokenResponse> {
      const res = await registerApi(payload);
      this.setSession(res);
      return res;
    },

    async fetchMe(silentError = false): Promise<UserOut> {
      const me = await getMeApi(silentError);
      this.user = me;
      uni.setStorageSync(USER_STORAGE_KEY, JSON.stringify(me));
      return me;
    },

    async fetchFamily(): Promise<FamilyDetailOut> {
      const family = await getFamilyApi();
      this.family = family;
      return family;
    },

    async joinFamily(inviteCode: string): Promise<FamilyDetailOut> {
      const family = await joinFamilyApi({ invite_code: inviteCode });
      this.family = family;
      await this.fetchMe();
      return family;
    },

    async updateFamilyName(name: string): Promise<FamilyDetailOut> {
      const family = await updateFamilyApi({ name });
      this.family = family;
      await this.fetchMe();
      return family;
    },

    logout(): void {
      this.token = "";
      this.user = null;
      this.family = null;
      clearAuthStorage();
    },

    async ensureAuth(): Promise<boolean> {
      if (!this.token) {
        this.hydrate();
      }
      if (!this.token) {
        uni.reLaunch({ url: "/pages/login/index" });
        return false;
      }
      if (!this.user) {
        try {
          await this.fetchMe(true);
        } catch {
          return false;
        }
      }
      return true;
    },
  },
});
