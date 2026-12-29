import { createRouter, createWebHistory } from 'vue-router';
const routes = [
  { path: '/orders', component: () => import('@/pages/orders/index.vue') },
];
export default createRouter({ history: createWebHistory(), routes });
