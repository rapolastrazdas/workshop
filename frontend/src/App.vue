<script setup lang="ts">
import { ref } from 'vue'
import { RouterLink, RouterView } from 'vue-router'
import { auth, clearSession } from './api'
import { router } from './router'
import DeleteAccountDialog from './components/DeleteAccountDialog.vue'
import { dismissNotice, notice } from './notices'

const deletingAccount = ref(false)

async function logout() {
  deletingAccount.value = false
  clearSession()
  await router.replace({ name: 'home' })
}
</script>

<template>
  <div class="app-shell">
    <header class="site-header">
      <RouterLink class="brand" :to="auth.session ? '/mano-kalades' : '/'">Urza's Workshop</RouterLink>
      <nav aria-label="Paskyra">
        <template v-if="auth.session">
          <span class="account-email">{{ auth.session.user.email }}</span>
          <button class="button" @click="logout">Atsijungti</button>
          <button class="button button-danger" @click="deletingAccount = true">Šalinti paskyrą</button>
        </template>
        <template v-else>
          <RouterLink class="button" to="/prisijungimas">Prisijungti</RouterLink>
          <RouterLink class="button button-primary" to="/registracija">Registruotis</RouterLink>
        </template>
      </nav>
    </header>
    <DeleteAccountDialog v-if="deletingAccount && auth.session" @close="deletingAccount = false" />
    <main id="main-content">
      <VSnackbar :model-value="Boolean(notice.message)" :timeout="-1" :attach="notice.target ?? false"
        location="bottom center" :color="notice.kind === 'error' ? '#991b1b' : '#374151'">
        <span class="notice-banner" :role="notice.kind === 'error' ? 'alert' : 'status'">
          <span v-if="notice.kind === 'error'" class="error-icon" aria-hidden="true">!</span>
          {{ notice.message }}
        </span>
        <template #actions>
          <button class="notice-close" type="button" aria-label="Uždaryti pranešimą" @click="dismissNotice">×</button>
        </template>
      </VSnackbar>
      <RouterView :key="$route.path" />
    </main>
    <footer class="site-footer">
      <p>Urza’s Workshop yra neoficialus gerbėjų turinys, leidžiamas pagal „Fan Content Policy“. Jo nepatvirtino ir neremia „Wizards“. Dalis naudojamos medžiagos priklauso „Wizards of the Coast“. ©Wizards of the Coast LLC.</p>
      <p>Kortų duomenys ir vaizdai – <a href="https://scryfall.com" target="_blank" rel="noopener noreferrer">Scryfall</a></p>
    </footer>
  </div>
</template>
