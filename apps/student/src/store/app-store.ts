import { create } from "zustand";
import { persist } from "zustand/middleware";

export type AppLanguage = "EN" | "HI";

interface AppStoreState {
  language: AppLanguage;
  setLanguage: (language: AppLanguage) => void;
}

export const useAppStore = create<AppStoreState>()(
  persist(
    (set) => ({
      language: "EN",
      setLanguage: (language) => set({ language }),
    }),
    {
      name: "idisha-student-store",
      partialize: (state) => ({ language: state.language }),
    },
  ),
);
