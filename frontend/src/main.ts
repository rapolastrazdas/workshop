import { createApp } from 'vue'
import { createVuetify } from 'vuetify'
import { VSnackbar } from 'vuetify/components/VSnackbar'
import 'vuetify/styles'
import App from './App.vue'
import { router } from './router'
import './style.css'

createApp(App).use(router).use(createVuetify({ components: { VSnackbar } })).mount('#app')
