<template>
  <div class="fa-page home-page">
    <div class="home-page__body">
      <FaDashboardSkeleton v-if="loading" />
      <template v-else>
        <ElRow :gutter="16" class="home-page__row">
          <ElCol :xs="24" class="home-page__col">
            <div class="mb-4 shrink-0">
              <Banner />
            </div>
            <ElCard
              v-if="canLogins"
              shadow="hover"
              body-class="flex flex-1 flex-col min-h-0"
              class="fa-card home-page__card overflow-hidden border border-(--el-border-color-lighter) rounded-xl flex flex-col"
            >
              <template #header>
                <div class="flex flex-wrap gap-3 items-start justify-between w-full">
                  <div>
                    <div class="flex items-center gap-2">
                      <span
                        class="inline-flex size-6 shrink-0 items-center justify-center rounded-md bg-theme/10 text-theme"
                      >
                        <FaSvgIcon icon="ri:calendar-line" />
                      </span>
                      <span
                        class="text-base font-semibold tracking-[0.02em]"
                        style="color: var(--el-text-color-primary)"
                        >系统动态日历</span
                      >
                    </div>
                    <p
                      class="mt-0.5 text-xs font-normal leading-[1.45]"
                      style="color: var(--el-text-color-secondary)"
                    >
                      最近登录动态
                    </p>
                  </div>
                </div>
              </template>
              <div class="home-page__calendar">
                <FaCalendar :initial-events="calendarEvents" readonly :demo="false" />
              </div>
            </ElCard>
          </ElCol>
        </ElRow>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
defineOptions({ name: "Home", inheritAttrs: false });

import { computed, ref } from "vue";
import { useHomeData } from "./composables/useHomeData";
import Banner from "./modules/banner.vue";
import { checkPerm } from "@/utils/checkPerm";

const { calendarEvents } = useHomeData();
const loading = ref(false);

const canLogins = computed(() => checkPerm("module_system:login_log:query"));
</script>
<style scoped>
.home-page {
  height: 100%;
  min-height: 0;
}

.home-page__body {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
  padding-right: 2px;
  overflow: clip auto;
  scrollbar-gutter: stable;
  overscroll-behavior: contain;
}

.home-page__row {
  flex: 1;
  min-height: 0;
}

.home-page__col {
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.home-page__card {
  flex: 1;
  min-height: 27rem;
  margin-top: 0;
}

.home-page__calendar {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
}

</style>
