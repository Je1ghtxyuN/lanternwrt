import { createApp } from 'vue'
import './style.css'
import App from './App.vue'
import { init } from './state'
createApp(App).mount('#app')
void init()
