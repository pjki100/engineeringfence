import { onUnmounted } from 'vue';
export function useTimer() {
  const timer = setInterval(() => {}, 1000);
  onUnmounted(() => clearInterval(timer));
  return timer;
}
