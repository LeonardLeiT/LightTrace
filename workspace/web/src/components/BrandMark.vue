<template>
  <div class="brand-mark">
    <img src="/assets/lighttrace.png" alt="">
    <strong>Light<span>Trace</span></strong>
  </div>
</template>

<style scoped>
.brand-mark { display: flex; align-items: center; gap: 10px; font-size: 23px; letter-spacing: -.045em; white-space: nowrap }
img { width: 36px; height: 36px; border-radius: 22%; box-shadow: 0 3px 8px #0b14351a }
span { color: #156bd2 }
@supports (background-clip: text) {
  span { background: linear-gradient(110deg, #245bd6, #0087a3); background-clip: text; color: transparent }
}
aside .brand-mark { font-size: 21px; gap: 9px; margin-right: auto }
aside img { width: 34px; height: 34px; box-shadow: none }
@media(max-width:560px) {
  .brand-mark { font-size: 18px; gap: 7px }
  img { width: 30px; height: 30px }
}
</style>
