<template>
  <div>
    <button v-hasPermi="[]">Empty permission</button>
    <span v-for="item in list">{{ item }}</span>
    <span v-for="item in list" v-if="show" :key="item.id">{{ item }}</span>
  </div>
</template>
<script setup>
import axios from 'axios';
axios.get('/x');
const list = [1, 2];
const show = true;
</script>
<style>
.bad { color: red; }
</style>
