(() => {
  const CALORIES_PER_MIN = {
    running: 10.5,
    cycling: 8.5,
    hiit: 11.0,
    swimming: 9.0,
    "strength training": 5.8,
    walking: 4.2,
    yoga: 3.2,
  };

  const METRIC_META = {
    steps: { label: "Steps", color: "#10b981", unit: "" },
    calories: { label: "Calories", color: "#f97316", unit: " kcal" },
    duration_minutes: { label: "Workout Time", color: "#6366f1", unit: " min" },
  };

  const state = {
    selectedDate: localTodayIso(),
    chartMetric: "steps",
    dashboard: null,
    activitiesById: new Map(),
  };

  const el = {
    selectedDate: document.getElementById("selected-date"),
    openQuickLogBtn: document.getElementById("open-quick-log-btn"),
    tabs: document.querySelectorAll(".tab"),
    views: document.querySelectorAll(".view"),
    segBtns: document.querySelectorAll(".seg-btn"),
    catBtns: document.querySelectorAll(".cat-btn"),
    chips: document.querySelectorAll(".chip"),
    workoutChips: document.getElementById("workout-chips"),
    exerciseTypeField: document.getElementById("exercise-type-field"),

    // KPIs
    dailySteps: document.getElementById("daily-steps"),
    dailyStepsTarget: document.getElementById("daily-steps-target"),
    stepsPct: document.getElementById("steps-pct"),
    stepsProgress: document.getElementById("steps-progress"),

    dailyCalories: document.getElementById("daily-calories"),
    dailyCaloriesTarget: document.getElementById("daily-calories-target"),
    caloriesPct: document.getElementById("calories-pct"),
    caloriesProgress: document.getElementById("calories-progress"),

    dailyMinutes: document.getElementById("daily-minutes"),
    dailyMinutesTarget: document.getElementById("daily-minutes-target"),
    minutesPct: document.getElementById("minutes-pct"),
    minutesProgress: document.getElementById("minutes-progress"),

    weeklyWorkouts: document.getElementById("weekly-workouts"),
    weeklyWorkoutsGoalInline: document.getElementById("weekly-workouts-goal-inline"),
    weeklyWorkoutsPct: document.getElementById("weekly-workouts-pct"),
    weeklyWorkoutsProgress: document.getElementById("weekly-workouts-progress"),
    dailyWorkoutsNote: document.getElementById("daily-workouts-note"),

    // Weekly section
    weeklyRangeLabel: document.getElementById("weekly-range-label"),
    weeklyTotalSteps: document.getElementById("weekly-total-steps"),
    weeklyTotalCalories: document.getElementById("weekly-total-calories"),
    weeklyTotalMinutes: document.getElementById("weekly-total-minutes"),
    weeklyAvgSteps: document.getElementById("weekly-avg-steps"),
    weeklyChart: document.getElementById("weekly-chart"),
    breakdownList: document.getElementById("breakdown-list"),
    recentList: document.getElementById("recent-list"),

    // Log form
    activityForm: document.getElementById("activity-form"),
    formCategory: document.getElementById("form-category"),
    formDate: document.getElementById("form-date"),
    formExercise: document.getElementById("form-exercise"),
    formDuration: document.getElementById("form-duration"),
    formCalories: document.getElementById("form-calories"),
    formSteps: document.getElementById("form-steps"),
    formNotes: document.getElementById("form-notes"),
    estimateCaloriesBtn: document.getElementById("estimate-calories-btn"),
    resetFormBtn: document.getElementById("reset-form-btn"),

    // History
    historySearch: document.getElementById("history-search"),
    historyCategory: document.getElementById("history-category"),
    historyDate: document.getElementById("history-date"),
    clearFiltersBtn: document.getElementById("clear-filters-btn"),
    historyList: document.getElementById("history-list"),

    // Goals
    goalsForm: document.getElementById("goals-form"),
    goalSteps: document.getElementById("goal-steps"),
    goalCalories: document.getElementById("goal-calories"),
    goalMinutes: document.getElementById("goal-minutes"),
    goalWeeklyWorkouts: document.getElementById("goal-weekly-workouts"),

    // Edit modal
    editModal: document.getElementById("edit-modal"),
    editForm: document.getElementById("edit-form"),
    editId: document.getElementById("edit-id"),
    editCategory: document.getElementById("edit-category"),
    editDate: document.getElementById("edit-date"),
    editExercise: document.getElementById("edit-exercise"),
    editDuration: document.getElementById("edit-duration"),
    editCalories: document.getElementById("edit-calories"),
    editSteps: document.getElementById("edit-steps"),
    editNotes: document.getElementById("edit-notes"),
    closeEditModal: document.getElementById("close-edit-modal"),
    cancelEditBtn: document.getElementById("cancel-edit-btn"),

    toast: document.getElementById("toast"),
  };

  function localTodayIso() {
    const now = new Date();
    const offsetMs = now.getTimezoneOffset() * 60000;
    return new Date(now.getTime() - offsetMs).toISOString().slice(0, 10);
  }

  function escapeHtml(text) {
    return String(text ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatNumber(val) {
    return Number(val || 0).toLocaleString();
  }

  let toastTimer = null;
  function showToast(message, isError = false) {
    el.toast.textContent = message;
    el.toast.classList.toggle("error", isError);
    el.toast.classList.remove("hidden");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      el.toast.classList.add("hidden");
    }, 3000);
  }

  async function apiFetch(url, options = {}) {
    const response = await fetch(url, {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.error || `Request failed (${response.status})`);
    }
    return data;
  }

  function switchTab(tabName) {
    el.tabs.forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tab === tabName);
    });
    el.views.forEach((view) => {
      view.classList.toggle("active", view.id === `view-${tabName}`);
    });
    if (tabName === "history") {
      loadHistory();
    }
  }

  function setProgress(fillEl, pctEl, value, goal) {
    const safeGoal = Math.max(1, Number(goal) || 1);
    const pct = Math.round((Number(value || 0) / safeGoal) * 100);
    pctEl.textContent = `${pct}%`;
    fillEl.style.width = `${Math.min(100, Math.max(0, pct))}%`;
  }

  function renderDashboard(data) {
    state.dashboard = data;
    const { daily, weekly, breakdown, goals, recent_activities: recent } = data;

    recent.forEach((item) => state.activitiesById.set(item.id, item));

    el.dailySteps.textContent = formatNumber(daily.steps);
    el.dailyStepsTarget.textContent = `Goal: ${formatNumber(goals.daily_steps_goal)} steps`;
    setProgress(el.stepsProgress, el.stepsPct, daily.steps, goals.daily_steps_goal);

    el.dailyCalories.textContent = formatNumber(daily.calories);
    el.dailyCaloriesTarget.textContent = `Goal: ${formatNumber(goals.daily_calories_goal)} kcal`;
    setProgress(el.caloriesProgress, el.caloriesPct, daily.calories, goals.daily_calories_goal);

    el.dailyMinutes.textContent = formatNumber(daily.duration_minutes);
    el.dailyMinutesTarget.textContent = `Goal: ${formatNumber(goals.daily_minutes_goal)} min`;
    setProgress(el.minutesProgress, el.minutesPct, daily.duration_minutes, goals.daily_minutes_goal);

    el.weeklyWorkouts.textContent = formatNumber(weekly.workouts_count);
    el.weeklyWorkoutsGoalInline.textContent = `/ ${goals.weekly_workouts_goal}`;
    el.dailyWorkoutsNote.textContent = `${daily.workouts_count} workout${daily.workouts_count === 1 ? "" : "s"} on ${daily.short_date}`;
    setProgress(el.weeklyWorkoutsProgress, el.weeklyWorkoutsPct, weekly.workouts_count, goals.weekly_workouts_goal);

    el.weeklyRangeLabel.textContent = `${weekly.start_date} to ${weekly.end_date}`;
    el.weeklyTotalSteps.textContent = formatNumber(weekly.total_steps);
    el.weeklyTotalCalories.textContent = `${formatNumber(weekly.total_calories)} kcal`;
    el.weeklyTotalMinutes.textContent = `${formatNumber(weekly.total_minutes)} min`;
    el.weeklyAvgSteps.textContent = formatNumber(weekly.avg_steps);

    renderWeeklyChart(weekly.days, goals);
    renderBreakdown(breakdown);
    renderActivityList(el.recentList, recent.slice(0, 8), "No activities logged yet. Click '+ Log Activity' to start!");

    // Sync goals form
    el.goalSteps.value = goals.daily_steps_goal;
    el.goalCalories.value = goals.daily_calories_goal;
    el.goalMinutes.value = goals.daily_minutes_goal;
    el.goalWeeklyWorkouts.value = goals.weekly_workouts_goal;
  }

  function renderWeeklyChart(days, goals) {
    const metric = state.chartMetric;
    const meta = METRIC_META[metric];
    const goalMap = {
      steps: goals.daily_steps_goal,
      calories: goals.daily_calories_goal,
      duration_minutes: goals.daily_minutes_goal,
    };
    const goalValue = goalMap[metric] || 0;
    const maxData = Math.max(...days.map((d) => d[metric]), goalValue, 10);
    const niceMax = Math.ceil(maxData * 1.12);

    const width = 640;
    const height = 220;
    const padLeft = 18;
    const padRight = 18;
    const padTop = 24;
    const padBottom = 38;
    const plotW = width - padLeft - padRight;
    const plotH = height - padTop - padBottom;
    const slotW = plotW / days.length;
    const barW = Math.min(46, slotW * 0.56);

    const goalY = padTop + plotH - (goalValue / niceMax) * plotH;

    const barsSvg = days
      .map((day, idx) => {
        const val = day[metric];
        const barH = Math.max(val > 0 ? 4 : 0, (val / niceMax) * plotH);
        const x = padLeft + idx * slotW + (slotW - barW) / 2;
        const y = padTop + plotH - barH;
        const isSelected = day.date === state.selectedDate;
        const fill = isSelected ? meta.color : `${meta.color}b8`;
        const stroke = isSelected ? "#0f172a" : "none";

        return `
          <g class="chart-bar" data-date="${escapeHtml(day.date)}">
            <title>${escapeHtml(day.short_date)}: ${formatNumber(val)}${meta.unit}</title>
            <rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW.toFixed(1)}" height="${barH.toFixed(1)}"
                  rx="7" fill="${fill}" stroke="${stroke}" stroke-width="${isSelected ? 2 : 0}" />
            <text x="${(x + barW / 2).toFixed(1)}" y="${Math.max(14, y - 7).toFixed(1)}"
                  text-anchor="middle" font-size="11" font-weight="600" fill="#334155">
              ${val > 0 ? formatNumber(val) : "0"}
            </text>
            <text x="${(x + barW / 2).toFixed(1)}" y="${height - 16}"
                  text-anchor="middle" font-size="12" font-weight="${isSelected ? "700" : "600"}"
                  fill="${isSelected ? "#0f172a" : "#64748b"}">
              ${escapeHtml(day.label)}
            </text>
            <text x="${(x + barW / 2).toFixed(1)}" y="${height - 2}"
                  text-anchor="middle" font-size="10" fill="#94a3b8">
              ${escapeHtml(day.short_date)}
            </text>
          </g>
        `;
      })
      .join("");

    const goalLineSvg =
      goalValue > 0
        ? `
        <line x1="${padLeft}" y1="${goalY.toFixed(1)}" x2="${width - padRight}" y2="${goalY.toFixed(1)}"
              stroke="#94a3b8" stroke-dasharray="5 4" stroke-width="1.4" />
        <text x="${width - padRight}" y="${Math.max(12, goalY - 5).toFixed(1)}"
              text-anchor="end" font-size="10.5" font-weight="600" fill="#64748b">
          Goal: ${formatNumber(goalValue)}${meta.unit}
        </text>
      `
        : "";

    el.weeklyChart.innerHTML = `
      <svg class="chart-svg" viewBox="0 0 ${width} ${height}" role="img" aria-label="7-day ${meta.label} bar chart">
        <line x1="${padLeft}" y1="${padTop + plotH}" x2="${width - padRight}" y2="${padTop + plotH}" stroke="#cbd5e1" stroke-width="1.2" />
        ${goalLineSvg}
        ${barsSvg}
      </svg>
    `;

    el.weeklyChart.querySelectorAll(".chart-bar").forEach((node) => {
      node.addEventListener("click", () => {
        const clickedDate = node.dataset.date;
        if (clickedDate) {
          state.selectedDate = clickedDate;
          el.selectedDate.value = clickedDate;
          loadDashboard();
        }
      });
    });
  }

  function renderBreakdown(breakdown) {
    if (!breakdown.length) {
      el.breakdownList.innerHTML = `<div class="empty-state">No workouts logged in this 7-day window.</div>`;
      return;
    }
    const maxCal = Math.max(...breakdown.map((b) => b.calories), 1);
    el.breakdownList.innerHTML = breakdown
      .map((item) => {
        const widthPct = Math.max(6, Math.round((item.calories / maxCal) * 100));
        return `
          <div>
            <div class="breakdown-item-head">
              <strong>${escapeHtml(item.exercise_type)} (${item.count}x)</strong>
              <span>${formatNumber(item.calories)} kcal · ${formatNumber(item.duration_minutes)} min</span>
            </div>
            <div class="progress-track">
              <div class="progress-fill fill-indigo" style="width: ${widthPct}%"></div>
            </div>
          </div>
        `;
      })
      .join("");
  }

  function renderActivityList(container, items, emptyMessage) {
    if (!items.length) {
      container.innerHTML = `<div class="empty-state">${escapeHtml(emptyMessage)}</div>`;
      return;
    }
    container.innerHTML = items
      .map((item) => {
        const isSteps = item.category === "steps";
        const badgeText = isSteps ? "STP" : "WKT";
        const badgeClass = isSteps ? "badge-steps" : "badge-workout";
        const metrics = [];
        if (item.steps > 0) metrics.push(`${formatNumber(item.steps)} steps`);
        if (item.duration_minutes > 0) metrics.push(`${formatNumber(item.duration_minutes)} min`);
        if (item.calories > 0) metrics.push(`${formatNumber(item.calories)} kcal`);

        return `
          <div class="activity-item">
            <div class="activity-main">
              <div class="activity-badge ${badgeClass}">${badgeText}</div>
              <div>
                <div class="activity-title">${escapeHtml(item.exercise_type)}</div>
                <div class="activity-meta">${escapeHtml(item.activity_date)} · ${escapeHtml(metrics.join(" · "))}</div>
                ${item.notes ? `<div class="activity-notes">${escapeHtml(item.notes)}</div>` : ""}
              </div>
            </div>
            <div class="activity-actions">
              <button type="button" class="btn btn-ghost btn-sm" data-edit-id="${item.id}">Edit</button>
              <button type="button" class="btn btn-danger-ghost btn-sm" data-delete-id="${item.id}">Delete</button>
            </div>
          </div>
        `;
      })
      .join("");

    container.querySelectorAll("[data-edit-id]").forEach((btn) => {
      btn.addEventListener("click", () => openEditModal(Number(btn.dataset.editId)));
    });
    container.querySelectorAll("[data-delete-id]").forEach((btn) => {
      btn.addEventListener("click", () => handleDeleteActivity(Number(btn.dataset.deleteId)));
    });
  }

  async function loadDashboard() {
    try {
      const data = await apiFetch(`/api/dashboard?date=${encodeURIComponent(state.selectedDate)}`);
      renderDashboard(data);
    } catch (err) {
      showToast(err.message, true);
    }
  }

  async function loadHistory() {
    const params = new URLSearchParams();
    if (el.historySearch.value.trim()) params.set("search", el.historySearch.value.trim());
    if (el.historyCategory.value) params.set("category", el.historyCategory.value);
    if (el.historyDate.value) params.set("date", el.historyDate.value);

    try {
      const data = await apiFetch(`/api/activities?${params.toString()}`);
      data.activities.forEach((item) => state.activitiesById.set(item.id, item));
      renderActivityList(el.historyList, data.activities, "No matching fitness records found.");
    } catch (err) {
      showToast(err.message, true);
    }
  }

  function setFormCategory(category) {
    el.formCategory.value = category;
    el.catBtns.forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.category === category);
    });
    const isSteps = category === "steps";
    el.workoutChips.style.display = isSteps ? "none" : "flex";
    if (isSteps) {
      el.formExercise.value = "Daily Steps";
      el.formDuration.value = "0";
      if (Number(el.formSteps.value || 0) === 0) {
        el.formSteps.value = "5000";
        el.formCalories.value = String(Math.round(5000 * 0.035));
      }
    } else {
      if (el.formExercise.value === "Daily Steps" || !el.formExercise.value.trim()) {
        el.formExercise.value = "Running";
        el.formSteps.value = "0";
      }
      if (Number(el.formDuration.value || 0) === 0) {
        el.formDuration.value = "30";
        el.formCalories.value = "315";
      }
    }
  }

  function estimateCalories() {
    const category = el.formCategory.value;
    const steps = Number(el.formSteps.value || 0);
    const duration = Number(el.formDuration.value || 0);
    const exKey = el.formExercise.value.trim().toLowerCase();

    if (category === "steps" || (duration === 0 && steps > 0)) {
      const est = Math.round(steps * 0.035);
      el.formCalories.value = String(est);
      showToast(`Estimated ${est} kcal from ${formatNumber(steps)} steps.`);
      return;
    }

    const rate = CALORIES_PER_MIN[exKey] ?? 6.5;
    const est = Math.round(duration * rate);
    el.formCalories.value = String(est);
    showToast(`Estimated ${est} kcal for ${duration} min of ${el.formExercise.value.trim() || "workout"}.`);
  }

  async function handleCreateActivity(event) {
    event.preventDefault();
    const payload = {
      activity_date: el.formDate.value || state.selectedDate,
      category: el.formCategory.value,
      exercise_type: el.formExercise.value.trim(),
      duration_minutes: Number(el.formDuration.value || 0),
      calories: Number(el.formCalories.value || 0),
      steps: Number(el.formSteps.value || 0),
      notes: el.formNotes.value.trim(),
    };

    try {
      await apiFetch("/api/activities", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      showToast("Fitness activity saved!");
      el.formNotes.value = "";
      state.selectedDate = payload.activity_date;
      el.selectedDate.value = payload.activity_date;
      await loadDashboard();
      switchTab("dashboard");
    } catch (err) {
      showToast(err.message, true);
    }
  }

  function openEditModal(activityId) {
    const item = state.activitiesById.get(activityId);
    if (!item) return;
    el.editId.value = String(item.id);
    el.editCategory.value = item.category;
    el.editDate.value = item.activity_date;
    el.editExercise.value = item.exercise_type;
    el.editDuration.value = String(item.duration_minutes);
    el.editCalories.value = String(item.calories);
    el.editSteps.value = String(item.steps);
    el.editNotes.value = item.notes || "";
    el.editModal.classList.remove("hidden");
  }

  function closeEditModal() {
    el.editModal.classList.add("hidden");
  }

  async function handleUpdateActivity(event) {
    event.preventDefault();
    const id = Number(el.editId.value);
    const payload = {
      category: el.editCategory.value,
      activity_date: el.editDate.value,
      exercise_type: el.editExercise.value.trim(),
      duration_minutes: Number(el.editDuration.value || 0),
      calories: Number(el.editCalories.value || 0),
      steps: Number(el.editSteps.value || 0),
      notes: el.editNotes.value.trim(),
    };
    try {
      await apiFetch(`/api/activities/${id}`, {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      closeEditModal();
      showToast("Record updated!");
      await loadDashboard();
      if (document.getElementById("view-history").classList.contains("active")) {
        await loadHistory();
      }
    } catch (err) {
      showToast(err.message, true);
    }
  }

  async function handleDeleteActivity(activityId) {
    try {
      await apiFetch(`/api/activities/${activityId}`, { method: "DELETE" });
      state.activitiesById.delete(activityId);
      showToast("Record deleted.");
      await loadDashboard();
      if (document.getElementById("view-history").classList.contains("active")) {
        await loadHistory();
      }
    } catch (err) {
      showToast(err.message, true);
    }
  }

  async function handleSaveGoals(event) {
    event.preventDefault();
    const payload = {
      daily_steps_goal: Number(el.goalSteps.value),
      daily_calories_goal: Number(el.goalCalories.value),
      daily_minutes_goal: Number(el.goalMinutes.value),
      weekly_workouts_goal: Number(el.goalWeeklyWorkouts.value),
    };
    try {
      await apiFetch("/api/goals", {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      showToast("Daily & weekly goals updated!");
      await loadDashboard();
    } catch (err) {
      showToast(err.message, true);
    }
  }

  function bindEvents() {
    el.selectedDate.value = state.selectedDate;
    el.formDate.value = state.selectedDate;

    el.selectedDate.addEventListener("change", () => {
      if (el.selectedDate.value) {
        state.selectedDate = el.selectedDate.value;
        el.formDate.value = state.selectedDate;
        loadDashboard();
      }
    });

    el.openQuickLogBtn.addEventListener("click", () => {
      el.formDate.value = state.selectedDate;
      switchTab("log");
    });

    el.tabs.forEach((tab) => {
      tab.addEventListener("click", () => switchTab(tab.dataset.tab));
    });

    document.querySelectorAll("[data-jump-tab]").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.jumpTab));
    });

    el.segBtns.forEach((btn) => {
      btn.addEventListener("click", () => {
        state.chartMetric = btn.dataset.metric;
        el.segBtns.forEach((b) => b.classList.toggle("active", b === btn));
        if (state.dashboard) {
          renderWeeklyChart(state.dashboard.weekly.days, state.dashboard.goals);
        }
      });
    });

    el.catBtns.forEach((btn) => {
      btn.addEventListener("click", () => setFormCategory(btn.dataset.category));
    });

    el.chips.forEach((chip) => {
      chip.addEventListener("click", () => {
        setFormCategory("workout");
        el.formExercise.value = chip.dataset.ex;
      });
    });

    el.estimateCaloriesBtn.addEventListener("click", estimateCalories);
    el.activityForm.addEventListener("submit", handleCreateActivity);
    el.resetFormBtn.addEventListener("click", () => {
      setTimeout(() => {
        el.formDate.value = state.selectedDate;
        setFormCategory("workout");
      }, 0);
    });

    el.historySearch.addEventListener("input", loadHistory);
    el.historyCategory.addEventListener("change", loadHistory);
    el.historyDate.addEventListener("change", loadHistory);
    el.clearFiltersBtn.addEventListener("click", () => {
      el.historySearch.value = "";
      el.historyCategory.value = "";
      el.historyDate.value = "";
      loadHistory();
    });

    el.goalsForm.addEventListener("submit", handleSaveGoals);
    el.editForm.addEventListener("submit", handleUpdateActivity);
    el.closeEditModal.addEventListener("click", closeEditModal);
    el.cancelEditBtn.addEventListener("click", closeEditModal);
    el.editModal.addEventListener("click", (e) => {
      if (e.target === el.editModal) closeEditModal();
    });
  }

  bindEvents();
  loadDashboard();
})();
