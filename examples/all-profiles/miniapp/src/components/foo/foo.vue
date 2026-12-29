<template>
  <view class="foo">{{ label }}</view>
</template>
<script>
export default {
  name: 'Foo',
  props: {
    label: {
      type: String,
      default: ''
    }
  }
};
</script>
