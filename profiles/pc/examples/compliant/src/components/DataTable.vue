<template>
  <table>
    <tr v-for="row in rows" :key="row.id"><td>{{ row.name }}</td></tr>
  </table>
</template>
<script setup lang="ts">
defineProps<{ rows: Array<{ id: string; name: string }> }>();
</script>
<style scoped>
table { width: 100%; }
</style>
