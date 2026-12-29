<template>
  <view>
    <view v-for="row in rows" :key="row.id">{{ row.name }}</view>
  </view>
</template>
<script>
export default {
  data() {
    return {
      rows: []
    };
  }
};
</script>
