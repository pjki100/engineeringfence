<template>
  <div>
    <button v-hasRole="['admin']">Admin</button>
    <button v-hasPermi="[item.hasPermi]">Dynamic</button>
  </div>
</template>
<script setup lang="ts">
const item = { hasPermi: 'orders:edit' };
</script>
<style scoped></style>
