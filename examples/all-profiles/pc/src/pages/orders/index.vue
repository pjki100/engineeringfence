<template>
  <div>
    <button v-hasPermi="['orders:add']" @click="add">新增</button>
    <ul>
      <li v-for="item in list" :key="item.id">{{ item.name }}</li>
    </ul>
    <p v-if="loading">加载中</p>
  </div>
</template>
<script setup lang="ts">
import { ref } from 'vue';
import { listOrders } from '@/api/orders';
const list = ref<Array<{ id: string; name: string }>>([]);
const loading = ref(false);
async function load() {
  loading.value = true;
  try {
    await listOrders({ pageNum: 1, pageSize: 20 });
  } finally {
    loading.value = false;
  }
}
function add() {}
load();
</script>
<style scoped lang="less">
.list { color: #333; }
</style>
