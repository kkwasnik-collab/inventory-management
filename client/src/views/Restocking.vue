<template>
  <div class="restocking">
    <div class="page-header">
      <h2>Restocking</h2>
      <p>Choose a budget and review the recommended purchase order based on forecasted demand.</p>
    </div>

    <div v-if="loading" class="loading">Loading demand forecasts...</div>
    <div v-else-if="loadError" class="error">{{ loadError }}</div>
    <div v-else>
      <div class="card budget-card">
        <div class="card-header">
          <h3 class="card-title">Budget</h3>
          <span class="budget-readout">{{ formatCurrency(budget) }}</span>
        </div>
        <input
          v-model.number="budget"
          type="range"
          min="0"
          max="60000"
          step="500"
          class="budget-slider"
          aria-label="Restocking budget"
        />
        <div class="slider-scale">
          <span>$0</span>
          <span>$60,000</span>
        </div>
      </div>

      <div class="stats-grid">
        <div class="stat-card info">
          <div class="stat-label">Budget Used</div>
          <div class="stat-value">{{ formatCurrency(budgetUsed) }}</div>
        </div>
        <div class="stat-card success">
          <div class="stat-label">Remaining</div>
          <div class="stat-value">{{ formatCurrency(remaining) }}</div>
        </div>
        <div class="stat-card warning">
          <div class="stat-label">Longest Lead Time</div>
          <div class="stat-value">{{ longestLeadTime }} days</div>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">Recommended Items ({{ recommendations.length }})</h3>
          <button
            class="place-order-btn"
            :disabled="recommendations.length === 0 || submitting"
            @click="placeOrder"
          >
            {{ submitting ? 'Placing Order...' : 'Place Order' }}
          </button>
        </div>

        <div v-if="submitError" class="error submit-error">{{ submitError }}</div>

        <div v-if="recommendations.length === 0" class="empty-state">
          No items fit within the current budget. Increase the budget to see recommendations.
        </div>
        <div v-else class="table-container">
          <table>
            <thead>
              <tr>
                <th>SKU</th>
                <th>Item</th>
                <th>Trend</th>
                <th>Quantity</th>
                <th>Unit Cost</th>
                <th>Line Cost</th>
                <th>Lead Time</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="rec in recommendations" :key="rec.sku">
                <td><strong>{{ rec.sku }}</strong></td>
                <td>{{ rec.name }}</td>
                <td><span :class="['badge', rec.trend]">{{ rec.trend }}</span></td>
                <td>{{ rec.quantity }}</td>
                <td>{{ formatCurrency(rec.unit_cost, true) }}</td>
                <td><strong>{{ formatCurrency(rec.line_cost, true) }}</strong></td>
                <td>{{ rec.lead_time_days }} days</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api'
import { formatCurrencyWithDecimals } from '../utils/currency'

const router = useRouter()

const loading = ref(true)
const loadError = ref(null)
const forecasts = ref([])
const budget = ref(20000)
const submitting = ref(false)
const submitError = ref(null)

// Per-unit and per-line costs pass alwaysCents so they read $12.50, never $12.5.
// Summary figures (budget, stat cards) show whole dollars when whole, else 2 decimals,
// so a single decimal can never appear.
const formatCurrency = (value, alwaysCents = false) => {
  const n = Number(value)
  return formatCurrencyWithDecimals(n, 'USD', !alwaysCents && Number.isInteger(n) ? 0 : 2)
}

const growth = (f) =>
  f.current_demand > 0 ? (f.forecasted_demand - f.current_demand) / f.current_demand : 0

// Greedy pick: rank increasing before stable, then by percent growth, and add each
// item only if it still fits in the remaining budget (skip and continue otherwise).
const recommendations = computed(() => {
  const trendRank = { increasing: 0, stable: 1 }
  const ranked = forecasts.value
    // Skip forecasts without cost or lead time: null * qty would read as free and the server rejects them
    .filter((f) => f.trend in trendRank && f.unit_cost != null && f.lead_time_days != null)
    .sort((a, b) => trendRank[a.trend] - trendRank[b.trend] || growth(b) - growth(a))

  let left = budget.value
  const picked = []
  for (const f of ranked) {
    const quantity = f.forecasted_demand
    const lineCost = quantity * f.unit_cost
    if (quantity > 0 && lineCost <= left) {
      left -= lineCost
      picked.push({
        sku: f.item_sku,
        name: f.item_name,
        trend: f.trend,
        quantity,
        unit_cost: f.unit_cost,
        line_cost: lineCost,
        lead_time_days: f.lead_time_days
      })
    }
  }
  return picked
})

const budgetUsed = computed(() => recommendations.value.reduce((s, r) => s + r.line_cost, 0))
// Round to cents and clamp so float error never renders as "$-0.00"
const remaining = computed(() => Math.max(0, Math.round((budget.value - budgetUsed.value) * 100) / 100))
const longestLeadTime = computed(() =>
  recommendations.value.reduce((m, r) => Math.max(m, r.lead_time_days), 0)
)

const loadForecasts = async () => {
  try {
    loading.value = true
    forecasts.value = await api.getDemandForecasts()
  } catch (err) {
    loadError.value = 'Failed to load demand forecasts: ' + err.message
  } finally {
    loading.value = false
  }
}

const placeOrder = async () => {
  submitError.value = null
  submitting.value = true
  try {
    await api.createRestockOrder({
      items: recommendations.value.map((r) => ({ sku: r.sku, quantity: r.quantity }))
    })
    router.push('/orders')
  } catch (err) {
    submitError.value = 'Failed to place order: ' + (err.response?.data?.detail || err.message)
  } finally {
    submitting.value = false
  }
}

onMounted(loadForecasts)
</script>

<style scoped>
.budget-card {
  margin-bottom: 1.5rem;
}

.budget-readout {
  font-size: 1.5rem;
  font-weight: 700;
  color: #0f172a;
}

.budget-slider {
  width: 100%;
  accent-color: #3b82f6;
}

.slider-scale {
  display: flex;
  justify-content: space-between;
  font-size: 0.813rem;
  color: #64748b;
}

.place-order-btn {
  background: #0f172a;
  color: white;
  border: none;
  border-radius: 6px;
  padding: 0.5rem 1.25rem;
  font-size: 0.875rem;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.2s;
}

.place-order-btn:hover:not(:disabled) {
  background: #1e293b;
}

.place-order-btn:disabled {
  background: #cbd5e1;
  cursor: not-allowed;
}

.submit-error {
  margin: 0 0 1rem;
}

.empty-state {
  padding: 2rem;
  text-align: center;
  color: #64748b;
}
</style>
