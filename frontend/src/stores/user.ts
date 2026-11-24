import { defineStore } from "pinia";
import {
  bindContactApi,
  changePasswordApi,
  deactivateAccountApi,
  getLoginLogsApi,
  getMeApi,
  loginApi,
  loginCodeApi,
  logoutApi,
  registerApi,
  resetPasswordApi,
  sendCodeApi,
  updateProfileApi,
} from "@/api/auth";
import {
  getFamilyApi,
  joinFamilyApi,
  leaveFamilyApi,
  removeFamilyMemberApi,
  resetInviteCodeApi,
  transferAdminApi,
  updateFamilyApi,
} from "@/api/family";
import {
  clearAuthStorage,
  REFRESH_TOKEN_STORAGE_KEY,
  TOKEN_STORAGE_KEY,
  USER_STORAGE_KEY,
} from "@/api/request";
import type {
  BindContactPayload,
  FamilyDetailOut,
  LoginCodePayload,
  LoginLogOut,
  LoginPayload,
  RegisterPayload,
  ResetPasswordPayload,
  SendCodePayload,
  SendCodeResponse,
  TokenResponse,
  UpdateProfilePayload,
  UserOut,
} from "@/api/types";

export const useUserStore = defineStore("user", {
  state: () => ({
    token: "" as string,
    refreshToken: "" as string,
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
        const savedRefresh = uni.getStorageSync(REFRESH_TOKEN_STORAGE_KEY) as
          | string
          | undefined;
        const savedUser = uni.getStorageSync(USER_STORAGE_KEY) as string | undefined;
        this.token = savedToken || "";
        this.refreshToken = savedRefresh || "";
        this.user = savedUser ? (JSON.parse(savedUser) as UserOut) : null;
      } catch {
        this.token = "";
        this.refreshToken = "";
        this.user = null;
      }
    },

    setSession(res: TokenResponse): void {
      this.token = res.access_token;
      this.refreshToken = res.refresh_token || "";
      this.user = res.user;
      uni.setStorageSync(TOKEN_STORAGE_KEY, res.access_token);
      if (res.refresh_token) {
        uni.setStorageSync(REFRESH_TOKEN_STORAGE_KEY, res.refresh_token);
      }
      uni.setStorageSync(USER_STORAGE_KEY, JSON.stringify(res.user));
    },

    async login(payload: LoginPayload): Promise<TokenResponse> {
      const res = await loginApi(payload);
      this.setSession(res);
      return res;
    },

    async loginWithCode(payload: LoginCodePayload): Promise<TokenResponse> {
      const res = await loginCodeApi(payload);
      this.setSession(res);
      return res;
    },

    async sendVerificationCode(payload: SendCodePayload): Promise<SendCodeResponse> {
      return await sendCodeApi(payload);
    },

    async resetPassword(payload: ResetPasswordPayload): Promise<void> {
      await resetPasswordApi(payload);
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

    async updateProfile(payload: UpdateProfilePayload): Promise<UserOut> {
      const updated = await updateProfileApi(payload);
      this.user = updated;
      uni.setStorageSync(USER_STORAGE_KEY, JSON.stringify(updated));
      if (this.family) {
        await this.fetchFamily();
      }
      return updated;
    },

    async bindContact(payload: BindContactPayload): Promise<UserOut> {
      const updated = await bindContactApi(payload);
      this.user = updated;
      uni.setStorageSync(USER_STORAGE_KEY, JSON.stringify(updated));
      return updated;
    },

    async fetchLoginLogs(): Promise<LoginLogOut[]> {
      return await getLoginLogsApi();
    },

    async changePassword(oldPassword: string, newPassword: string): Promise<void> {
      const res = await changePasswordApi({
        old_password: oldPassword,
        new_password: newPassword,
      });
      if (res.access_token) {
        this.token = res.access_token;
        uni.setStorageSync(TOKEN_STORAGE_KEY, res.access_token);
      }
      if (res.refresh_token) {
        this.refreshToken = res.refresh_token;
        uni.setStorageSync(REFRESH_TOKEN_STORAGE_KEY, res.refresh_token);
      }
    },

    async deactivateAccount(password: string): Promise<void> {
      await deactivateAccountApi(password);
      this.token = "";
      this.refreshToken = "";
      this.user = null;
      this.family = null;
      clearAuthStorage();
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

    async leaveFamily(newFamilyName?: string): Promise<FamilyDetailOut> {
      const family = await leaveFamilyApi(
        newFamilyName ? { new_family_name: newFamilyName } : {},
      );
      this.family = family;
      await this.fetchMe();
      return family;
    },

    async resetInviteCode(): Promise<FamilyDetailOut> {
      const family = await resetInviteCodeApi();
      this.family = family;
      await this.fetchMe();
      return family;
    },

    async transferAdmin(targetUserId: number): Promise<FamilyDetailOut> {
      const family = await transferAdminApi({ target_user_id: targetUserId });
      this.family = family;
      await this.fetchMe();
      return family;
    },

    async removeMember(userId: number): Promise<FamilyDetailOut> {
      const family = await removeFamilyMemberApi(userId);
      this.family = family;
      return family;
    },

    async updateFamilyName(name: string): Promise<FamilyDetailOut> {
      const family = await updateFamilyApi({ name });
      this.family = family;
      await this.fetchMe();
      return family;
    },

    async logout(): Promise<void> {
      try {
        if (this.token) {
          await logoutApi(this.refreshToken || undefined);
        }
      } catch {
        // always clear local session even if network is offline
      } finally {
        this.token = "";
        this.refreshToken = "";
        this.user = null;
        this.family = null;
        clearAuthStorage();
      }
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
