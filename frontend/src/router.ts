import { createRouter, createWebHistory } from 'vue-router'
import { ApiError, auth, scheduleExpiry, verifySession } from './api'
import AuthView from './views/AuthView.vue'
import HomeView from './views/HomeView.vue'
import DecksView from './views/DecksView.vue'
import DeckView from './views/DeckView.vue'
import { clearNoticeOnNavigation, showNotice } from './notices'

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'home', component: HomeView },
    { path: '/registracija', alias: '/register', name: 'register', component: AuthView, props: { mode: 'register' } },
    { path: '/prisijungimas', alias: '/login', name: 'login', component: AuthView, props: { mode: 'login' } },
    { path: '/mano-kalades', alias: '/decks', name: 'decks', component: DecksView, meta: { requiresAuth: true } },
    { path: '/kalades/:id', alias: '/decks/:id', name: 'deck', component: DeckView, meta: { requiresAuth: true } },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

router.beforeEach(async (to) => {
  if (!auth.session) {
    if (to.meta.requiresAuth) {
      showNotice('Norėdami peržiūrėti kalades, prisijunkite.', '/prisijungimas')
      return { name: 'login' }
    }
    return true
  }
  try {
    const signedIn = await verifySession()
    if (!signedIn && to.name !== 'login') return { name: 'login' }
    if (signedIn && ['login', 'register'].includes(String(to.name))) return { name: 'decks' }
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      if (to.name !== 'login') return { name: 'login' }
    } else {
      showNotice(error instanceof Error ? error.message : 'Nepavyko patikrinti sesijos.',
        to.meta.requiresAuth ? '/prisijungimas' : to.path, 'error')
      if (to.meta.requiresAuth) return { name: 'login' }
    }
  }
  return true
})

router.afterEach((to, _from, failure) => {
  if (!failure) clearNoticeOnNavigation(to.path)
})

window.addEventListener('workshop:session-expired', () => {
  void router.replace({ name: 'login' })
})

void router.isReady().then(scheduleExpiry)
