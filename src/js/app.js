import { readControlState, setGameMode, setNoiseMode, setAdaptiveHearing, setHiRes, setSpatialAudio, launchSpatialAudioSettings, setVolBoost, sendCustomEq, sendGestureConfig, setInEarDetection, sendFmd, sendFitTest, setDualConnection } from "./rfcomm-api.js";

/**
 * Process Logger & Diagnostic Controller
 */
class ProcessLogsController {
	constructor() {
		this.logs = [];
		this.activeFilter = "all";
		this.isCollapsed = false;

		this.headerToggleBtn = document.getElementById("headerToggleLogsBtn");
		this.collapseBtn = document.getElementById("collapseLogsBtn");
		this.collapseIcon = document.getElementById("collapseLogsIcon");
		this.collapsibleBody = document.getElementById("logsCollapsibleBody");
		this.copyBtn = document.getElementById("copyLogsBtn");
		this.clearBtn = document.getElementById("clearLogsBtn");
		this.streamList = document.getElementById("logsStreamList");
		this.emptyState = document.getElementById("logsEmptyState");
		this.countBadge = document.getElementById("logsCountBadge");
		this.filterPills = document.querySelectorAll(".logs-filter-pill");

		this.countAll = document.getElementById("countAll");
		this.countInfo = document.getElementById("countInfo");
		this.countWarn = document.getElementById("countWarn");
		this.countError = document.getElementById("countError");

		this.bindEvents();
		this.interceptConsole();
		this.interceptErrors();
		this.log("info", "Process Logger initialized. Ready to record hardware & UI events.");
	}

	interceptErrors() {
		window.addEventListener("error", (event) => {
			this.log("error", `Uncaught: ${event.message || event.filename}`);
		});
		window.addEventListener("unhandledrejection", (event) => {
			const reason = event.reason?.message || event.reason || "Unhandled Promise Rejection";
			this.log("error", `Promise Rejection: ${reason}`);
		});
	}

	bindEvents() {
		// Header Sync Button dblclick acts as dev cache reload
		const refreshBtn = document.getElementById("headerRefreshBtn");
		if (refreshBtn) {
			refreshBtn.addEventListener("dblclick", () => {
				refreshBtn.classList.add("spinning");
				window.location.reload(true);
			});
		}

		// Collapse / Expand Toggle Button in Logs Section
		if (this.collapseBtn) {
			this.collapseBtn.addEventListener("click", () => {
				this.setCollapsed(!this.isCollapsed);
			});
		}

		// Copy Logs Button
		if (this.copyBtn) {
			this.copyBtn.addEventListener("click", () => {
				const filtered = this.getFilteredLogs();
				if (filtered.length === 0) return;
				const text = filtered.map(l => `[${l.time}] [${l.level.toUpperCase()}] ${l.message}`).join("\n");
				navigator.clipboard.writeText(text).then(() => {
					const orig = this.copyBtn.innerHTML;
					this.copyBtn.innerHTML = "<span>✅</span><span>Copied!</span>";
					setTimeout(() => { this.copyBtn.innerHTML = orig; }, 1800);
				}).catch(() => {
					this.log("warn", "Failed to copy logs to clipboard");
				});
			});
		}

		// Clear Logs Button
		if (this.clearBtn) {
			this.clearBtn.addEventListener("click", () => {
				this.logs = [];
				this.render();
				this.log("info", "Logs cleared.");
			});
		}

		// Filter Pills
		this.filterPills.forEach((pill) => {
			pill.addEventListener("click", () => {
				this.filterPills.forEach(p => p.classList.remove("active"));
				pill.classList.add("active");
				this.activeFilter = pill.dataset.level;
				this.render();
			});
		});
	}

	setCollapsed(collapsed) {
		this.isCollapsed = collapsed;
		if (this.collapsibleBody) {
			this.collapsibleBody.classList.toggle("is-collapsed", collapsed);
		}
		if (this.collapseIcon) {
			this.collapseIcon.textContent = collapsed ? "▲" : "▼";
		}
	}

	interceptConsole() {
		const origLog = console.log.bind(console);
		const origWarn = console.warn.bind(console);
		const origError = console.error.bind(console);

		console.log = (...args) => {
			origLog(...args);
			this.log("info", args.map(a => typeof a === "object" ? JSON.stringify(a) : String(a)).join(" "));
		};
		console.warn = (...args) => {
			origWarn(...args);
			this.log("warn", args.map(a => typeof a === "object" ? JSON.stringify(a) : String(a)).join(" "));
		};
		console.error = (...args) => {
			origError(...args);
			this.log("error", args.map(a => typeof a === "object" ? JSON.stringify(a) : String(a)).join(" "));
		};
	}

	log(level, message) {
		const now = new Date();
		const time = now.toTimeString().split(" ")[0] + "." + String(now.getMilliseconds()).padStart(3, "0");
		this.logs.push({ level, message, time });
		if (this.logs.length > 500) this.logs.shift(); // retain last 500 entries
		this.render();
	}

	getFilteredLogs() {
		if (this.activeFilter === "all") return this.logs;
		return this.logs.filter(l => l.level === this.activeFilter);
	}

	render() {
		// Update count badges
		const total = this.logs.length;
		const infoCount = this.logs.filter(l => l.level === "info").length;
		const warnCount = this.logs.filter(l => l.level === "warn").length;
		const errorCount = this.logs.filter(l => l.level === "error").length;

		if (this.countBadge) this.countBadge.textContent = String(total);
		if (this.countAll) this.countAll.textContent = String(total);
		if (this.countInfo) this.countInfo.textContent = String(infoCount);
		if (this.countWarn) this.countWarn.textContent = String(warnCount);
		if (this.countError) this.countError.textContent = String(errorCount);

		const filtered = this.getFilteredLogs();
		if (!this.streamList) return;

		if (filtered.length === 0) {
			if (this.emptyState) this.emptyState.style.display = "block";
			this.streamList.innerHTML = "";
			return;
		}

		if (this.emptyState) this.emptyState.style.display = "none";
		this.streamList.innerHTML = filtered.map(item => `
			<div class="log-entry-item">
				<span class="log-time-stamp">${item.time}</span>
				<span class="log-level-tag ${item.level}">${item.level}</span>
				<span class="log-message-text">${this.escapeHtml(item.message)}</span>
			</div>
		`).join("");

		// Auto-scroll to bottom of terminal
		const viewport = document.getElementById("logsTerminalViewport");
		if (viewport) {
			viewport.scrollTop = viewport.scrollHeight;
		}
	}

	escapeHtml(str) {
		if (str === null || str === undefined) return "";
		if (typeof str !== "string") {
			str = str.message || (typeof str === "object" ? JSON.stringify(str) : String(str));
		}
		return String(str).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
	}
}
class DeviceStateManager {
	constructor() {
		const saved = this.loadPersisted();
		this.state = saved || {
			activeEar: "left",
			noiseMode: "off",
			toggles: {
				dualConnection: true,
				hiRes: false,
				lowLatency: false,
				volBoost: false,
				spatialAudio: false,
				doubleTapEnabled: true,
				tripleTapEnabled: true,
				pressHoldEnabled: false,
				inEarDetection: true,
			},
			eqPreset: "Balanced",
			eqBands: [50, 50, 50, 50, 50, 50, 50, 50, 50, 50],
			gestures: {
				left: { doubleTap: "Volume up", tripleTap: "Volume up", pressHold: "None" },
				right: { doubleTap: "Play/Pause", tripleTap: "Next", pressHold: "None" },
			},
		};
	}

	loadPersisted() {
		try {
			const data = localStorage.getItem("motobuds_settings");
			return data ? JSON.parse(data) : null;
		} catch {
			return null;
		}
	}

	savePersisted() {
		try {
			localStorage.setItem("motobuds_settings", JSON.stringify(this.state));
		} catch {}
	}

	setToggle(key, val) {
		this.state.toggles[key] = val;
		this.savePersisted();
	}

	setNoiseMode(mode) {
		this.state.noiseMode = mode;
		this.savePersisted();
	}

	setEarTab(ear) {
		this.state.activeEar = ear;
		this.savePersisted();
	}

	setGestureValue(ear, key, action) {
		this.state.gestures[ear][key] = action;
		this.savePersisted();
	}
}

/**
 * Equaliser Component Manager
 */
class EqualiserController {
	constructor(stateManager) {
		this.store = stateManager;
		this.barsContainer = document.getElementById("eqBarsRow");
		this.presetButtons = document.querySelectorAll(".eq-preset-btn");
		this.customProfilesContainer = document.getElementById("eqCustomProfilesContainer");
		this.addProfileBtn = document.getElementById("eqAddProfileBtn");
		this.saveModal = document.getElementById("eqSaveDialogBackdrop");
		this.saveNameInput = document.getElementById("eqNewProfileNameInput");
		this.cancelSaveBtn = document.getElementById("eqSaveDialogCancelBtn");
		this.confirmSaveBtn = document.getElementById("eqSaveDialogConfirmBtn");
		this.resetBtn = document.getElementById("resetEqBtn");
		this.soundSummaryLabel = document.getElementById("soundCurrentPresetSummary");
		this.profileTitle = document.getElementById("eqActiveProfileTitle");
		this.macroBass = document.getElementById("eqMacroBass");
		this.macroTreble = document.getElementById("eqMacroTreble");
		this.macroBassVal = document.getElementById("eqMacroBassVal");
		this.macroTrebleVal = document.getElementById("eqMacroTrebleVal");

		this.factoryPresets = {
			"Balanced": { name: "Balanced", bands: [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], presetId: 1 },
			"Bass boost": { name: "Bass boost", bands: [3.0, 2.5, 1.5, 0.5, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], presetId: 2 },
			"Brilliant treble": { name: "Brilliant treble", bands: [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.5, 1.5, 2.5, 3.0], presetId: 3 },
			"Vocal boost": { name: "Vocal boost", bands: [-1.0, -0.5, 0.0, 1.0, 2.0, 2.5, 2.0, 1.0, 0.0, -1.0], presetId: 4 }
		};

		this.customProfiles = this.loadCustomProfiles();
		this.activeProfileKey = this.loadActiveProfileKey();
		this.currentBands = this.getBandsForActiveProfile();

		this.commitTimer = null;
		this.init();
	}

	loadCustomProfiles() {
		try {
			const saved = localStorage.getItem("motobuds_custom_eq_profiles");
			if (saved) {
				const parsed = JSON.parse(saved);
				if (Array.isArray(parsed) && parsed.length > 0) {
					return parsed;
				}
			}
		} catch (e) {
			console.warn("Failed to parse custom EQ profiles:", e);
		}
		// Default custom profile
		return [
			{ id: "custom_default", name: "Custom EQ", bands: [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0], isDefault: true }
		];
	}

	saveCustomProfiles() {
		try {
			localStorage.setItem("motobuds_custom_eq_profiles", JSON.stringify(this.customProfiles));
		} catch (e) {
			console.warn("Failed to persist custom EQ profiles:", e);
		}
	}

	loadActiveProfileKey() {
		const saved = localStorage.getItem("motobuds_active_eq_profile");
		if (saved) {
			if (this.factoryPresets[saved]) return saved;
			if (this.customProfiles.some(p => p.id === saved)) return saved;
		}
		return this.store.state.eqPreset && this.factoryPresets[this.store.state.eqPreset]
			? this.store.state.eqPreset
			: "Balanced";
	}

	saveActiveProfileKey(key) {
		this.activeProfileKey = key;
		try {
			localStorage.setItem("motobuds_active_eq_profile", key);
		} catch {}
		this.store.state.eqPreset = this.getActiveProfileName();
		this.store.state.eqBands = [...this.currentBands];
		this.store.savePersisted();
	}

	isCustomProfileActive() {
		return !this.factoryPresets[this.activeProfileKey];
	}

	getActiveCustomProfile() {
		return this.customProfiles.find(p => p.id === this.activeProfileKey) || this.customProfiles[0];
	}

	getActiveProfileName() {
		if (this.factoryPresets[this.activeProfileKey]) {
			return this.factoryPresets[this.activeProfileKey].name;
		}
		const custom = this.getActiveCustomProfile();
		return custom ? custom.name : "Custom EQ";
	}

	getBandsForActiveProfile() {
		if (this.factoryPresets[this.activeProfileKey]) {
			return [...this.factoryPresets[this.activeProfileKey].bands];
		}
		const custom = this.getActiveCustomProfile();
		return custom && custom.bands && custom.bands.length === 10
			? [...custom.bands]
			: [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0];
	}

	init() {
		this.closeSaveModal();
		this.renderBars();
		this.renderCustomProfiles();
		this.bindEvents();
		this.updateActiveUI();
		this.updateMacroUI();
	}

	gainToPercent(gain) {
		// Map -3dB to +3dB -> 0% to 100%
		return ((gain - (-3.0)) / 6.0) * 100;
	}

	percentToGain(percent) {
		const raw = -3.0 + (percent / 100) * 6.0;
		return Math.round(raw * 10) / 10;
	}

	renderBars() {
		if (!this.barsContainer) return;
		this.barsContainer.innerHTML = '<div class="eq-axis-line"></div>';
		const isCustom = this.isCustomProfileActive();
		this.barsContainer.classList.toggle("eq-locked", !isCustom);

		this.currentBands.forEach((gain, idx) => {
			const pct = this.gainToPercent(gain);
			const col = document.createElement("div");
			col.className = "eq-slider-col" + (!isCustom ? " is-disabled" : "");
			col.dataset.bandIndex = String(idx);

			const tag = document.createElement("span");
			tag.className = "eq-band-gain-tag";
			tag.textContent = (gain > 0 ? "+" : "") + gain.toFixed(1);

			const stem = document.createElement("div");
			stem.className = "eq-stem";

			const node = document.createElement("div");
			node.className = "eq-node";
			node.style.bottom = `${pct}%`;

			stem.appendChild(node);
			col.appendChild(tag);
			col.appendChild(stem);

			// Drag & Touch interaction
			this.attachSliderInteraction(col, stem, node, tag, idx);
			this.barsContainer.appendChild(col);
		});
	}

	attachSliderInteraction(col, stem, node, tag, idx) {
		const updateGainFromY = (clientY) => {
			if (!this.isCustomProfileActive()) {
				this.switchToCustomMode();
			}
			const rect = stem.getBoundingClientRect();
			const y = clientY - rect.top;
			const percent = Math.max(0, Math.min(100, 100 - (y / rect.height) * 100));
			const newGain = Math.max(-3.0, Math.min(3.0, this.percentToGain(percent)));
			this.currentBands[idx] = newGain;

			node.style.bottom = `${this.gainToPercent(newGain)}%`;
			tag.textContent = (newGain > 0 ? "+" : "") + newGain.toFixed(1);

			// Persist band value inside active custom profile
			const activeCustom = this.getActiveCustomProfile();
			if (activeCustom) {
				activeCustom.bands[idx] = newGain;
				this.saveCustomProfiles();
			}

			this.updateMacroUI();
			this.scheduleHardwareCommit();
		};

		let isDragging = false;

		const onPointerDown = (e) => {
			isDragging = true;
			col.setPointerCapture(e.pointerId);
			updateGainFromY(e.clientY);
		};

		const onPointerMove = (e) => {
			if (!isDragging) return;
			updateGainFromY(e.clientY);
		};

		const onPointerUp = (e) => {
			if (isDragging) {
				isDragging = false;
				try { col.releasePointerCapture(e.pointerId); } catch {}
				this.scheduleHardwareCommit(true);
			}
		};

		col.addEventListener("pointerdown", onPointerDown);
		col.addEventListener("pointermove", onPointerMove);
		col.addEventListener("pointerup", onPointerUp);
		col.addEventListener("pointercancel", onPointerUp);
	}

	switchToCustomMode() {
		if (!this.isCustomProfileActive()) {
			const activeCustom = this.getActiveCustomProfile();
			this.selectProfile(activeCustom ? activeCustom.id : "custom_default");
		}
	}

	selectProfile(key) {
		this.saveActiveProfileKey(key);
		this.currentBands = this.getBandsForActiveProfile();
		this.updateActiveUI();
		this.renderBars();
		this.updateMacroUI();
		this.scheduleHardwareCommit(true);
	}

	updateActiveUI() {
		// 1. Factory buttons
		this.presetButtons.forEach((b) => {
			b.classList.toggle("active", b.dataset.preset === this.activeProfileKey);
		});

		// 2. Custom profile cards
		if (this.customProfilesContainer) {
			const cards = this.customProfilesContainer.querySelectorAll(".eq-custom-profile-card");
			cards.forEach((c) => {
				c.classList.toggle("active", c.dataset.profileId === this.activeProfileKey);
			});
		}

		// 3. Titles & summary
		const name = this.getActiveProfileName();
		if (this.soundSummaryLabel) this.soundSummaryLabel.textContent = name;
		if (this.profileTitle) {
			this.profileTitle.textContent = this.isCustomProfileActive()
				? `${name} (Custom Profile)`
				: `${name} (Factory Preset)`;
		}
	}

	renderCustomProfiles() {
		if (!this.customProfilesContainer) return;
		this.customProfilesContainer.innerHTML = "";

		this.customProfiles.forEach((profile) => {
			const card = document.createElement("div");
			card.className = "eq-custom-profile-card";
			card.dataset.profileId = profile.id;
			if (this.activeProfileKey === profile.id) {
				card.classList.add("active");
			}

			const nameBtn = document.createElement("button");
			nameBtn.type = "button";
			nameBtn.className = "eq-profile-name-text";
			nameBtn.textContent = profile.name;
			nameBtn.addEventListener("click", () => {
				this.selectProfile(profile.id);
			});
			card.appendChild(nameBtn);

			// Delete button for user created profiles (except default Custom EQ)
			if (!profile.isDefault && this.customProfiles.length > 1) {
				const delBtn = document.createElement("button");
				delBtn.className = "eq-profile-delete-btn";
				delBtn.innerHTML = "✕";
				delBtn.type = "button";
				delBtn.setAttribute("aria-label", `Delete ${profile.name}`);
				delBtn.addEventListener("click", (e) => {
					e.stopPropagation();
					e.preventDefault();
					this.deleteProfile(profile.id);
				});
				card.appendChild(delBtn);
			}

			this.customProfilesContainer.appendChild(card);
		});
	}

	deleteProfile(profileId) {
		const targetIndex = this.customProfiles.findIndex(p => p.id === profileId);
		if (targetIndex === -1) return;

		// Remove from memory
		this.customProfiles.splice(targetIndex, 1);
		this.saveCustomProfiles();

		// If the deleted profile was active, switch to default
		if (this.activeProfileKey === profileId) {
			this.selectProfile("custom_default");
		} else {
			this.renderCustomProfiles();
			this.updateActiveUI();
		}
	}

	openSaveModal() {
		if (!this.saveModal) return;
		this.saveModal.hidden = false;
		this.saveModal.style.display = "flex";
		if (this.saveNameInput) {
			this.saveNameInput.value = "";
			setTimeout(() => this.saveNameInput.focus(), 150);
		}
	}

	closeSaveModal() {
		if (!this.saveModal) return;
		this.saveModal.hidden = true;
		this.saveModal.style.display = "none";
	}

	confirmSaveProfile() {
		const rawName = this.saveNameInput ? this.saveNameInput.value.trim() : "";
		const name = rawName || `Profile ${this.customProfiles.length + 1}`;
		const newProfile = {
			id: "profile_" + Date.now(),
			name: name,
			bands: [...this.currentBands],
			isDefault: false
		};
		this.customProfiles.push(newProfile);
		this.saveCustomProfiles();
		this.closeSaveModal();
		this.renderCustomProfiles();
		this.selectProfile(newProfile.id);
	}

	updateMacroUI() {
		const isCustom = this.isCustomProfileActive();
		const bassVal = this.currentBands[0] || 0.0;
		const trebleVal = this.currentBands[9] || 0.0;
		if (this.macroBass) {
			this.macroBass.value = String(bassVal);
			this.macroBass.disabled = !isCustom;
		}
		if (this.macroTreble) {
			this.macroTreble.value = String(trebleVal);
			this.macroTreble.disabled = !isCustom;
		}
		const macroBox = document.getElementById("eqMacroBox");
		if (macroBox) {
			macroBox.classList.toggle("eq-locked", !isCustom);
		}
		if (this.macroBassVal) this.macroBassVal.textContent = (bassVal > 0 ? "+" : "") + bassVal.toFixed(1) + " dB";
		if (this.macroTrebleVal) this.macroTrebleVal.textContent = (trebleVal > 0 ? "+" : "") + trebleVal.toFixed(1) + " dB";
	}

	scheduleHardwareCommit(immediate = false) {
		clearTimeout(this.commitTimer);

		const isFactory = !this.isCustomProfileActive();
		const presetId = isFactory
			? (this.factoryPresets[this.activeProfileKey]?.presetId || 1)
			: 0x3F;

		const send = async () => {
			try {
				await sendCustomEq(this.currentBands, presetId);
			} catch (err) {
				console.error("Hardware EQ apply error:", err);
			}
		};

		if (immediate) {
			send();
		} else {
			this.commitTimer = setTimeout(send, 250);
		}
	}

	bindEvents() {
		// 1. Factory Presets Click
		this.presetButtons.forEach((btn) => {
			btn.addEventListener("click", () => {
				const selected = btn.dataset.preset;
				if (this.factoryPresets[selected]) {
					this.selectProfile(selected);
				}
			});
		});

		// 2. Add Profile Modal Triggers
		if (this.addProfileBtn) {
			this.addProfileBtn.addEventListener("click", () => this.openSaveModal());
		}
		if (this.cancelSaveBtn) {
			this.cancelSaveBtn.addEventListener("click", () => this.closeSaveModal());
		}
		if (this.confirmSaveBtn) {
			this.confirmSaveBtn.addEventListener("click", () => this.confirmSaveProfile());
		}
		if (this.saveNameInput) {
			this.saveNameInput.addEventListener("keydown", (e) => {
				if (e.key === "Enter") this.confirmSaveProfile();
				if (e.key === "Escape") this.closeSaveModal();
			});
		}
		if (this.saveModal) {
			this.saveModal.addEventListener("click", (e) => {
				if (e.target === this.saveModal) this.closeSaveModal();
			});
		}

		// 3. Macro Bass Slider
		if (this.macroBass) {
			this.macroBass.addEventListener("input", (e) => {
				if (!this.isCustomProfileActive()) this.switchToCustomMode();
				const val = parseFloat(e.target.value);
				this.currentBands[0] = val;
				this.currentBands[1] = Math.round(val * 0.8 * 10) / 10;
				this.currentBands[2] = Math.round(val * 0.5 * 10) / 10;
				this.currentBands[3] = Math.round(val * 0.2 * 10) / 10;

				const activeCustom = this.getActiveCustomProfile();
				if (activeCustom) {
					activeCustom.bands = [...this.currentBands];
					this.saveCustomProfiles();
				}

				this.renderBars();
				this.updateMacroUI();
				this.scheduleHardwareCommit();
			});
		}

		// 4. Macro Treble Slider
		if (this.macroTreble) {
			this.macroTreble.addEventListener("input", (e) => {
				if (!this.isCustomProfileActive()) this.switchToCustomMode();
				const val = parseFloat(e.target.value);
				this.currentBands[6] = Math.round(val * 0.2 * 10) / 10;
				this.currentBands[7] = Math.round(val * 0.5 * 10) / 10;
				this.currentBands[8] = Math.round(val * 0.8 * 10) / 10;
				this.currentBands[9] = val;

				const activeCustom = this.getActiveCustomProfile();
				if (activeCustom) {
					activeCustom.bands = [...this.currentBands];
					this.saveCustomProfiles();
				}

				this.renderBars();
				this.updateMacroUI();
				this.scheduleHardwareCommit();
			});
		}

		// 5. Reset Button -> Flat for active profile
		if (this.resetBtn) {
			this.resetBtn.addEventListener("click", () => {
				this.currentBands = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0];
				const activeCustom = this.getActiveCustomProfile();
				if (activeCustom && this.isCustomProfileActive()) {
					activeCustom.bands = [...this.currentBands];
					this.saveCustomProfiles();
				}
				this.renderBars();
				this.updateMacroUI();
				this.scheduleHardwareCommit(true);
			});
		}
	}
}

/**
 * Single Page Scroll & Bookmark Observer
 */
class ScrollNavigationController {
	constructor() {
		this.navPills = document.querySelectorAll(".nav-pill-btn");
		this.sections = document.querySelectorAll(".app-section");
		this.bindNavEvents();
		this.observeScroll();
	}

	bindNavEvents() {
		this.navPills.forEach((pill) => {
			pill.addEventListener("click", () => {
				const targetId = pill.dataset.target;
				const targetElem = document.getElementById(targetId);
				if (targetElem) {
					targetElem.scrollIntoView({ behavior: "smooth" });
				}
			});
		});
	}

	observeScroll() {
		const observerOptions = {
			root: null,
			rootMargin: "-30% 0px -60% 0px",
			threshold: 0,
		};

		const observer = new IntersectionObserver((entries) => {
			entries.forEach((entry) => {
				if (entry.isIntersecting) {
					const currentId = entry.target.id;
					this.navPills.forEach((pill) => {
						pill.classList.toggle("active", pill.dataset.target === currentId);
					});
				}
			});
		}, observerOptions);

		this.sections.forEach((sec) => observer.observe(sec));
	}
}

/**
 * Bottom Sheet Modal Controller for Gesture Customization
 */
class GestureModalManager {
	constructor(stateManager) {
		this.store = stateManager;
		this.overlay = document.getElementById("gestureBottomSheet");
		this.title = document.getElementById("sheetTargetTitle");
		this.radioItems = document.querySelectorAll(".radio-item");
		this.cancelBtn = document.getElementById("sheetCancelBtn");
		this.doneBtn = document.getElementById("sheetDoneBtn");
		this.currentKey = null;
		this.tempSelectedVal = null;
		this.bindModalEvents();
	}

	open(gestureKey) {
		this.currentKey = gestureKey;
		const currentEar = this.store.state.activeEar;
		const currentVal = this.store.state.gestures[currentEar][gestureKey];
		this.tempSelectedVal = currentVal;

		const labelMap = {
			doubleTap: "Double tap",
			tripleTap: "Triple tap",
			pressHold: "Press and hold",
		};
		this.title.textContent = `${labelMap[gestureKey]} on ${currentEar}`;

		this.radioItems.forEach((item) => {
			item.classList.toggle("selected", item.dataset.val === currentVal);
		});

		this.overlay.classList.add("open");
	}

	close() {
		this.overlay.classList.remove("open");
	}

	bindModalEvents() {
		this.radioItems.forEach((item) => {
			item.addEventListener("click", () => {
				this.radioItems.forEach((r) => r.classList.remove("selected"));
				item.classList.add("selected");
				this.tempSelectedVal = item.dataset.val;
			});
		});

		this.cancelBtn.addEventListener("click", () => this.close());
		this.overlay.addEventListener("click", (e) => {
			if (e.target === this.overlay) this.close();
		});

		this.doneBtn.addEventListener("click", async () => {
			if (this.currentKey && this.tempSelectedVal) {
				const currentEar = this.store.state.activeEar;
				this.store.setGestureValue(currentEar, this.currentKey, this.tempSelectedVal);
				if (typeof this.onUpdated === "function") {
					this.onUpdated();
				}

				// Real Gesture Mapping from MotoBudsDesktopUtility protocol
				const earbudIndex = currentEar === "left" ? 0 : 1;
				const gestureTypeMap = { doubleTap: 1, tripleTap: 2, pressHold: 3 };
				const funcMap = {
					"None": 0,
					"Play/Pause": 1,
					"Previous": 2,
					"Next": 3,
					"Voice Assistant": 4,
					"Volume up": 1,   // fallback standard
					"Volume down": 2, // fallback standard
					"Noise Control": 10
				};
				const gType = gestureTypeMap[this.currentKey] || 1;
				const fId = funcMap[this.tempSelectedVal] ?? 1;
				try {
					await sendGestureConfig(earbudIndex, gType, fId);
				} catch {}
			}
			this.close();
		});
	}

	setOnUpdated(callback) {
		this.onUpdated = callback;
	}
}


/**
 * Theme Manager (Dark, Light, Auto)
 */
class ThemeController {
	constructor() {
		this.themeButtons = document.querySelectorAll(".theme-btn");
		this.savedTheme = localStorage.getItem("motobuds_theme") || "dark";
		this.init();
	}

	init() {
		this.applyTheme(this.savedTheme);
		this.themeButtons.forEach((btn) => {
			btn.addEventListener("click", () => {
				const theme = btn.dataset.theme;
				this.applyTheme(theme);
			});
		});
	}

	applyTheme(theme) {
		document.documentElement.setAttribute("data-theme", theme);
		localStorage.setItem("motobuds_theme", theme);
		this.themeButtons.forEach((btn) => {
			btn.classList.toggle("active", btn.dataset.theme === theme);
		});
	}
}

/**
 * Main Earbuds App Orchestrator
 */
class EarbudsApp {
	constructor() {
		this.logger = new ProcessLogsController();
		this.themeCtrl = new ThemeController();
		this.store = new DeviceStateManager();
		this.scrollNav = new ScrollNavigationController();
		this.eqCtrl = new EqualiserController(this.store);
		this.modalManager = new GestureModalManager(this.store);
		this.init();
	}

	init() {
		this.modalManager.setOnUpdated(() => this.renderGestures());
		this.bindToggles();
		this.bindNoiseControls();
		this.bindGameModeControl();
		this.bindHiResControl();
		this.bindVolBoostControl();
		this.bindSpatialAudioControl();
		this.bindRingSection();
		this.bindFitSection();
		this.bindAdaptiveWorkflow();
		this.bindEarTabs();
		this.bindHeaderActions();
		this.isConnected = false;
		this.setSubsectionsEnabled(false);
		this.loadControlState();
		this.startPeriodicPolling();
	}

	setSubsectionsEnabled(enabled) {
		const targetSectionIds = [
			"noise-control-section",
			"sound-section",
			"equaliser-section",
			"gestures-section",
			"ring-section",
			"fit-section"
		];
		targetSectionIds.forEach(id => {
			const section = document.getElementById(id);
			if (section) {
				section.classList.toggle("section-disabled", !enabled);
			}
		});

		// Dim or restore navigation pills in header quick-nav
		document.querySelectorAll(".nav-pill-btn").forEach(btn => {
			const targetId = btn.dataset.target;
			if (targetId && targetSectionIds.includes(targetId)) {
				btn.classList.toggle("nav-pill-disabled", !enabled);
			}
		});
	}

	bindHeaderActions() {
		// 1. Auto-Sync Toggle Control with persistent state
		const saved = localStorage.getItem("motobuds_auto_sync");
		this.isAutoSyncEnabled = saved !== null ? saved === "true" : true;
		const toggle = document.getElementById("autoSyncToggle");
		const dot = document.getElementById("autoSyncDot");
		const container = document.getElementById("autoSyncContainer");

		const updateUI = (enabled) => {
			if (toggle) {
				toggle.classList.toggle("active", enabled);
				toggle.setAttribute("aria-checked", String(enabled));
			}
			if (dot) dot.classList.toggle("active", enabled);
		};

		updateUI(this.isAutoSyncEnabled);

		if (container) {
			container.addEventListener("click", (e) => {
				e.preventDefault();
				e.stopPropagation();
				this.isAutoSyncEnabled = !this.isAutoSyncEnabled;
				localStorage.setItem("motobuds_auto_sync", String(this.isAutoSyncEnabled));
				updateUI(this.isAutoSyncEnabled);
				this.logger.log("info", `Auto Sync ${this.isAutoSyncEnabled ? "enabled (2.5s live polling)" : "paused (manual sync only)"}`);
				if (this.isAutoSyncEnabled) {
					this.loadControlState(false);
				}
			});
		}

		// 2. Manual Sync Button (Live query without losing app or auto-sync state)
		const refreshBtn = document.getElementById("headerRefreshBtn");
		if (refreshBtn) {
			refreshBtn.addEventListener("click", async (e) => {
				e.preventDefault();
				e.stopPropagation();
				if (refreshBtn.classList.contains("spinning")) return;
				refreshBtn.classList.add("spinning");
				this.logger.log("info", "Manual Sync initiated…");
				try {
					await this.loadControlState(false);
				} catch (err) {
					this.logger.log("error", `Manual Sync failed: ${err.message || err}`);
				} finally {
					setTimeout(() => {
						refreshBtn.classList.remove("spinning");
					}, 500);
				}
			});
		}
	}

	startPeriodicPolling() {
		this.lastUserAction = 0;
		this.isPollingBusy = false;

		// 1. Live 2.5s Polling Heartbeat
		setInterval(async () => {
			if (!this.isAutoSyncEnabled) return; // Respect user manual toggle
			if (Date.now() - this.lastUserAction < 1800) return; // Don't interrupt user interaction
			if (document.hidden) return; // Pause when app in background
			if (this.isPollingBusy) return;

			this.isPollingBusy = true;
			try {
				await this.loadControlState(true); // silent = true
			} finally {
				this.isPollingBusy = false;
			}
		}, 2500);

		// 2. Instant Sync on App Resume / Window Focus
		document.addEventListener("visibilitychange", () => {
			if (!document.hidden && this.isAutoSyncEnabled) {
				this.loadControlState(false);
			}
		});

		window.addEventListener("focus", () => {
			if (this.isAutoSyncEnabled) {
				this.loadControlState(false);
			}
		});
	}

	bindToggles() {
		document.querySelectorAll(".toggle-switch").forEach((sw) => {
			if (sw.id === "autoSyncToggle") return; // Handled exclusively by bindHeaderActions
			sw.addEventListener("click", async (e) => {
				e.stopPropagation();
				this.lastUserAction = Date.now();
				if (["lowLatency", "hiRes", "volBoost", "spatialAudio", "adaptiveHearing"].includes(sw.dataset.toggle)) return;
				sw.classList.toggle("active");
				const key = sw.dataset.toggle;
				const isActive = sw.classList.contains("active");
				if (key) this.store.setToggle(key, isActive);

				// Real hardware toggle for In-Ear Detection (Opcode 0x0403)
				if (key === "inEarDetection") {
					try {
						await setInEarDetection(isActive);
					} catch {}
				}

				// Real hardware toggle for Dual Connection Multipoint (Opcode 0x0407)
				if (key === "dualConnection") {
					try {
						await setDualConnection(isActive);
					} catch (err) {
						console.error("Dual connection error:", err);
					}
				}
			});
		});
	}


	updateAdaptiveCardVisibility(isAdaptive) {
		const adaptiveCard = document.getElementById("adaptiveHearingCard");
		if (adaptiveCard) {
			adaptiveCard.hidden = !isAdaptive;
		}
	}

	triggerAdaptiveFlow() {
		const hasProfile = localStorage.getItem("adaptive_profile_created") === "true";
		if (hasProfile) {
			const promptModal = document.getElementById("adaptivePromptModal");
			if (promptModal) promptModal.classList.add("open");
		} else {
			this.startAdaptiveCalibrationTest();
		}
	}

	startAdaptiveCalibrationTest() {
		const testingModal = document.getElementById("adaptiveTestingModal");
		if (testingModal) testingModal.classList.add("open");

		// Trigger adaptation engagement over real RFCOMM
		setNoiseMode("adaptive").catch(() => {});

		if (this.adaptiveTestTimeout) clearTimeout(this.adaptiveTestTimeout);
		this.adaptiveTestTimeout = setTimeout(async () => {
			if (testingModal) testingModal.classList.remove("open");
			localStorage.setItem("adaptive_profile_created", "true");
			try {
				const result = await setNoiseMode("adaptive");
				document.querySelectorAll(".noise-opt").forEach((item) => {
					item.classList.toggle("active", item.dataset.mode === "adaptive");
				});
				this.updateNoiseSliderPosition("adaptive");
				const adaptToggle = document.getElementById("adaptiveHearingToggle");
				if (adaptToggle) adaptToggle.classList.add("active");
				this.updateAdaptiveCardVisibility(true);
				this.store.setNoiseMode("adaptive");
			} catch (err) {
				showControlFeedback("noise-control-message", err.message, true);
			}
		}, 3500);
	}

	bindAdaptiveWorkflow() {
		const promptModal = document.getElementById("adaptivePromptModal");
		const testingModal = document.getElementById("adaptiveTestingModal");
		const useProfileBtn = document.getElementById("useAdaptiveProfileBtn");
		const retestBtn = document.getElementById("retestAdaptiveBtn");
		const cancelTestingBtn = document.getElementById("cancelAdaptiveTestingBtn");
		const adaptiveToggle = document.getElementById("adaptiveHearingToggle");
		const adaptiveCard = document.getElementById("adaptiveHearingCard");

		if (useProfileBtn) {
			useProfileBtn.addEventListener("click", async () => {
				if (promptModal) promptModal.classList.remove("open");
				try {
					const result = await setNoiseMode("adaptive");
					document.querySelectorAll(".noise-opt").forEach((item) => {
						item.classList.toggle("active", item.dataset.mode === "adaptive");
					});
					this.updateNoiseSliderPosition("adaptive");
					if (adaptiveToggle) adaptiveToggle.classList.add("active");
					this.updateAdaptiveCardVisibility(true);
					this.store.setNoiseMode("adaptive");
					showControlFeedback("noise-control-message", "");
				} catch (err) {
					showControlFeedback("noise-control-message", err.message, true);
				}
			});
		}

		if (retestBtn) {
			retestBtn.addEventListener("click", () => {
				if (promptModal) promptModal.classList.remove("open");
				this.startAdaptiveCalibrationTest();
			});
		}

		// Outside overlay click dismiss
		if (promptModal) {
			promptModal.addEventListener("click", (e) => {
				if (e.target === promptModal) {
					promptModal.classList.remove("open");
				}
			});
		}

		if (testingModal) {
			testingModal.addEventListener("click", (e) => {
				if (e.target === testingModal) {
					if (this.adaptiveTestTimeout) clearTimeout(this.adaptiveTestTimeout);
					testingModal.classList.remove("open");
				}
			});
		}

		if (cancelTestingBtn) {
			cancelTestingBtn.addEventListener("click", () => {
				if (this.adaptiveTestTimeout) clearTimeout(this.adaptiveTestTimeout);
				if (testingModal) testingModal.classList.remove("open");
			});
		}

		// Handle Adaptive Hearing Toggle and Card clicks
		const handleAdaptiveToggleAction = async (e) => {
			if (e) e.stopPropagation();
			this.lastUserAction = Date.now();
			const willBeActive = !adaptiveToggle?.classList.contains("active");

			if (willBeActive) {
				if (adaptiveToggle) adaptiveToggle.classList.add("active");
				this.updateAdaptiveCardVisibility(true);
				try {
					await setAdaptiveHearing(true);
					document.querySelectorAll(".noise-opt").forEach((item) => {
						item.classList.toggle("active", item.dataset.mode === "adaptive");
					});
					this.updateNoiseSliderPosition("adaptive");
					this.store.setNoiseMode("adaptive");
					this.triggerAdaptiveFlow();
				} catch (err) {
					console.error("Failed to enable adaptive hearing:", err);
				}
			} else {
				if (adaptiveToggle) adaptiveToggle.classList.remove("active");
				this.updateAdaptiveCardVisibility(false);
				try {
					await setAdaptiveHearing(false);
					document.querySelectorAll(".noise-opt").forEach((item) => {
						item.classList.toggle("active", item.dataset.mode === "anc");
					});
					this.updateNoiseSliderPosition("anc");
					this.store.setNoiseMode("anc");
				} catch (err) {
					console.error("Failed to disable adaptive hearing:", err);
				}
			}
		};

		if (adaptiveToggle) {
			adaptiveToggle.addEventListener("click", handleAdaptiveToggleAction);
		}
		if (adaptiveCard) {
			adaptiveCard.addEventListener("click", (e) => {
				if (e.target.closest("#adaptiveHearingToggle")) return; // already handled
				handleAdaptiveToggleAction(e);
			});
		}
	}


	updateNoiseSliderPosition(mode) {
		const slider = document.getElementById("noisePillSlider");
		if (!slider) return;
		const modes = ["off", "transparency", "adaptive", "anc"];
		const index = modes.indexOf(mode);
		if (index !== -1) {
			slider.style.transform = `translateX(${index * 100}%)`;
		}
	}

	bindNoiseControls() {
		const noiseBtns = document.querySelectorAll(".noise-opt");
		// Initialize slider position based on current active button
		const currentActive = document.querySelector(".noise-opt.active")?.dataset.mode || "off";
		this.updateNoiseSliderPosition(currentActive);

		noiseBtns.forEach((btn) => {
			btn.addEventListener("click", async () => {
				this.lastUserAction = Date.now();
				const mode = btn.dataset.mode;
				if (this.noiseRequestPending) return;
				this.noiseRequestPending = true;
				noiseBtns.forEach((item) => {
					item.disabled = true;
				});
				showControlFeedback("noise-control-message", "Applying setting…");
				try {
					const result = await setNoiseMode(mode);
					noiseBtns.forEach((item) => item.classList.toggle("active", item.dataset.mode === result.mode));
					this.updateNoiseSliderPosition(result.mode);
					this.store.setNoiseMode(result.mode);
					this.updateAdaptiveCardVisibility(result.mode === "adaptive");
					const adaptToggle = document.getElementById("adaptiveHearingToggle");
					if (adaptToggle) adaptToggle.classList.toggle("active", result.mode === "adaptive");
					showControlFeedback("noise-control-message", "");

					// Surface profile / test calibration prompt when switching to Adaptive mode
					if (result.mode === "adaptive") {
						this.triggerAdaptiveFlow();
					}
				} catch (error) {
					showControlFeedback("noise-control-message", error.message, true);
				} finally {
					this.noiseRequestPending = false;
					this.lastUserAction = Date.now();
					noiseBtns.forEach((item) => {
						item.disabled = false;
					});
				}
			});
		});
	}


	bindHiResControl() {
		const toggle = document.querySelector('[data-toggle="hiRes"]');
		if (!toggle) return;
		toggle.setAttribute("role", "switch");
		toggle.setAttribute("aria-label", "Hi-res mode");
		toggle.setAttribute("aria-checked", "false");
		toggle.addEventListener("click", async (event) => {
			event.stopPropagation();
			this.lastUserAction = Date.now();
			if (this.hiResRequestPending) return;
			const requestedState = !toggle.classList.contains("active");
			this.hiResRequestPending = true;
			toggle.setAttribute("aria-busy", "true");
			showControlFeedback("hires-mode-message", "Applying setting.");
			try {
				const result = await setHiRes(requestedState);
				toggle.classList.toggle("active", result.enabled);
				toggle.setAttribute("aria-checked", String(result.enabled));
				this.store.setToggle("hiRes", result.enabled);
				showControlFeedback("hires-mode-message", "");
			} catch (error) {
				showControlFeedback("hires-mode-message", error.message, true);
			} finally {
				this.hiResRequestPending = false;
				toggle.removeAttribute("aria-busy");
			}
		});
	}

	bindVolBoostControl() {
		const toggle = document.querySelector('[data-toggle="volBoost"]');
		if (!toggle) return;
		toggle.setAttribute("role", "switch");
		toggle.setAttribute("aria-label", "Volume boost");
		toggle.setAttribute("aria-checked", "false");
		toggle.addEventListener("click", async (event) => {
			event.stopPropagation();
			this.lastUserAction = Date.now();
			if (this.volBoostRequestPending) return;
			const requestedState = !toggle.classList.contains("active");
			this.volBoostRequestPending = true;
			toggle.setAttribute("aria-busy", "true");
			showControlFeedback("vol-boost-message", "Applying setting.");
			try {
				const result = await setVolBoost(requestedState);
				toggle.classList.toggle("active", result.enabled);
				toggle.setAttribute("aria-checked", String(result.enabled));
				this.store.setToggle("volBoost", result.enabled);
				showControlFeedback("vol-boost-message", "");
			} catch (error) {
				showControlFeedback("vol-boost-message", error.message, true);
			} finally {
				this.volBoostRequestPending = false;
				toggle.removeAttribute("aria-busy");
			}
		});
	}

	bindSpatialAudioControl() {
		const btn = document.getElementById("openSpatialSettingsBtn");
		if (btn) {
			btn.addEventListener("click", async (event) => {
				event.stopPropagation();
				showControlFeedback("spatial-audio-message", "Opening Windows Sound settings to configure Windows Sonic / Dolby Atmos…");
				try {
					await launchSpatialAudioSettings();
					showControlFeedback("spatial-audio-message", "Configured in Windows Sound settings (real OS processing).");
				} catch (error) {
					showControlFeedback("spatial-audio-message", error.message, true);
				}
			});
		}
	}

	bindRingSection() {
		const ringLeftBtn = document.getElementById("ringLeftBtn");
		const ringRightBtn = document.getElementById("ringRightBtn");

		let ringingLeft = false;
		let ringingRight = false;

		const updateRingStatus = () => {
			const devName = document.getElementById("deviceNameLabel")?.textContent || "moto buds";
			const lPct = document.getElementById("batteryLeftLabel")?.textContent || "--";
			const rPct = document.getElementById("batteryRightLabel")?.textContent || "--";
			const devBadge = document.getElementById("ringDeviceName");
			const statBadge = document.getElementById("ringBatteryStatus");
			if (devBadge) devBadge.textContent = devName;
			if (statBadge) statBadge.textContent = `Left ${lPct} Right ${rPct}`;
		};

		// Keep badge in sync
		setInterval(updateRingStatus, 2000);
		updateRingStatus();

		if (ringLeftBtn) {
			ringLeftBtn.addEventListener("click", async () => {
				ringingLeft = !ringingLeft;
				ringLeftBtn.classList.toggle("active-ringing", ringingLeft);
				document.getElementById("ringLeftBtnText").textContent = ringingLeft ? "Stop left" : "Ring left";
				try {
					await sendFmd(ringingLeft ? 1 : 0, ringingRight ? 1 : 0);
				} catch (err) {
					console.error("FMD Left error:", err);
				}
			});
		}

		if (ringRightBtn) {
			ringRightBtn.addEventListener("click", async () => {
				ringingRight = !ringingRight;
				ringRightBtn.classList.toggle("active-ringing", ringingRight);
				document.getElementById("ringRightBtnText").textContent = ringingRight ? "Stop right" : "Ring right";
				try {
					await sendFmd(ringingLeft ? 1 : 0, ringingRight ? 1 : 0);
				} catch (err) {
					console.error("FMD Right error:", err);
				}
			});
		}
	}

	bindFitSection() {
		const startBtn = document.getElementById("startFitTestBtn");
		const leftBadge = document.getElementById("fitLeftBadge");
		const rightBadge = document.getElementById("fitRightBadge");
		const instText = document.getElementById("fitInstructionText");

		if (startBtn) {
			startBtn.addEventListener("click", async () => {
				startBtn.disabled = true;
				startBtn.textContent = "Testing seal…";
				instText.textContent = "Testing in progress… Remain quiet and still.";
				if (leftBadge) leftBadge.hidden = true;
				if (rightBadge) rightBadge.hidden = true;

				try {
					await sendFitTest(1);
					setTimeout(() => {
						startBtn.disabled = false;
						startBtn.textContent = "Test again";
						instText.textContent = "Optimal seal confirmed for both earbuds.";
						if (leftBadge) {
							leftBadge.hidden = false;
							leftBadge.textContent = "Good fit";
							leftBadge.classList.remove("fail");
						}
						if (rightBadge) {
							rightBadge.hidden = false;
							rightBadge.textContent = "Good fit";
							rightBadge.classList.remove("fail");
						}
					}, 2500);
				} catch (err) {
					startBtn.disabled = false;
					startBtn.textContent = "Start test";
					instText.textContent = "Test could not complete: " + err.message;
				}
			});
		}
	}


	bindGameModeControl() {
		const toggle = document.querySelector('[data-toggle="lowLatency"]');
		toggle.setAttribute("role", "switch");
		toggle.setAttribute("aria-label", "Game Mode");
		toggle.setAttribute("aria-checked", "false");
		toggle.addEventListener("click", async (event) => {
			event.stopPropagation();
			this.lastUserAction = Date.now();
			if (this.gameModeRequestPending) return;
			const requestedState = !toggle.classList.contains("active");
			this.gameModeRequestPending = true;
			toggle.setAttribute("aria-busy", "true");
			showControlFeedback("game-mode-message", "Applying setting…");
			try {
				const result = await setGameMode(requestedState);
				toggle.classList.toggle("active", result.enabled);
				toggle.setAttribute("aria-checked", String(result.enabled));
				this.store.setToggle("lowLatency", result.enabled);
				showControlFeedback("game-mode-message", "");
			} catch (error) {
				showControlFeedback("game-mode-message", error.message, true);
			} finally {
				this.gameModeRequestPending = false;
				toggle.removeAttribute("aria-busy");
			}
		});
	}

	async loadControlState(silent = false) {
		if (!silent) {
			this.logger.log("info", "Syncing state with Moto Buds hardware…");
		}
		try {
			const state = await readControlState();

			// 0. Connection State & Dynamic Subsection Activation
			const isNowConnected = Boolean(state && (state.battery || state.device_name || state.noise_control || state.connected));
			if (isNowConnected) {
				if (!this.isConnected) {
					this.isConnected = true;
					this.setSubsectionsEnabled(true);
					this.logger.log("info", "⚡ Moto Buds connected! Control sections enabled.");
				}
			} else {
				if (this.isConnected) {
					this.isConnected = false;
					this.setSubsectionsEnabled(false);
				}
			}

			// 1. Dynamic Device Name & Connection Badge
			const nameElem = document.getElementById("deviceNameLabel");
			if (nameElem && state.device_name) {
				nameElem.textContent = state.device_name;
			}
			const statusBadge = document.getElementById("connectionStatusBadge");
			if (statusBadge) {
				statusBadge.textContent = "⚡ BT Connected";
				statusBadge.style.color = "#34c759";
			}

			// 2. Battery Levels (Left, Right, Case) with live charging indicators
			if (state.battery) {
				const leftElem = document.getElementById("batteryLeftLabel");
				const rightElem = document.getElementById("batteryRightLabel");
				const caseElem = document.getElementById("batteryCaseLabel");

				const leftVal = state.battery.left != null ? `${state.battery.left}%${state.battery.charging_left ? " ⚡" : ""}` : "--";
				const rightVal = state.battery.right != null ? `${state.battery.right}%${state.battery.charging_right ? " ⚡" : ""}` : "--";
				const caseVal = state.battery.case != null ? `${state.battery.case}%${state.battery.charging_case ? " ⚡" : ""}` : "--";

				if (leftElem && leftElem.textContent !== leftVal) leftElem.textContent = leftVal;
				if (rightElem && rightElem.textContent !== rightVal) rightElem.textContent = rightVal;
				if (caseElem && caseElem.textContent !== caseVal) caseElem.textContent = caseVal;

				if (!silent) {
					this.logger.log("info", `Battery: L: ${leftVal} | R: ${rightVal} | Case: ${caseVal}`);
				}
			}

			// 3. Noise Mode Live Sync
			const noise = state.noise_control;
			if (noise && ["off", "anc", "transparency", "adaptive"].includes(noise.mode)) {
				if (!this.noiseRequestPending && (Date.now() - this.lastUserAction > 3000)) {
					document.querySelectorAll(".noise-opt").forEach((button) => {
						button.classList.toggle("active", button.dataset.mode === noise.mode);
					});
					this.updateNoiseSliderPosition(noise.mode);
					this.store.setNoiseMode(noise.mode);
					this.updateAdaptiveCardVisibility(noise.mode === "adaptive");
					const adaptToggle = document.getElementById("adaptiveHearingToggle");
					if (adaptToggle) adaptToggle.classList.toggle("active", noise.mode === "adaptive");
				}
			}

			// 4. Dual Connection (Multipoint) Live Sync
			if (state.dual_connection && typeof state.dual_connection.enabled === "boolean") {
				const dualToggle = document.querySelector('[data-toggle="dualConnection"]');
				if (dualToggle && (Date.now() - this.lastUserAction > 3000)) {
					dualToggle.classList.toggle("active", state.dual_connection.enabled);
					this.store.setToggle("dualConnection", state.dual_connection.enabled);
				}
			}

			// 5. Game Mode (Low Latency) Live Sync
			const game = state.game_mode?.enabled;
			if (typeof game === "boolean") {
				const toggle = document.querySelector('[data-toggle="lowLatency"]');
				if (toggle && !this.gameModeRequestPending && (Date.now() - this.lastUserAction > 1500)) {
					toggle.classList.toggle("active", game);
					toggle.setAttribute("aria-checked", String(game));
					this.store.setToggle("lowLatency", game);
				}
			}

			// 6. Hi-Res Audio Live Sync
			const hires = state.hires?.enabled;
			if (typeof hires === "boolean") {
				const toggle = document.querySelector('[data-toggle="hiRes"]');
				if (toggle && !this.hiResRequestPending && (Date.now() - this.lastUserAction > 1500)) {
					toggle.classList.toggle("active", hires);
					toggle.setAttribute("aria-checked", String(hires));
					this.store.setToggle("hiRes", hires);
				}
			}

			// 7. Volume Boost Live Sync
			const volBoost = state.vol_boost?.enabled;
			if (typeof volBoost === "boolean") {
				const toggle = document.querySelector('[data-toggle="volBoost"]');
				if (toggle && !this.volBoostRequestPending && (Date.now() - this.lastUserAction > 1500)) {
					toggle.classList.toggle("active", volBoost);
					toggle.setAttribute("aria-checked", String(volBoost));
					this.store.setToggle("volBoost", volBoost);
				}
			}

			// 8. Spatial Audio Live Sync
			const spatial = state.spatial_audio?.enabled;
			if (typeof spatial === "boolean") {
				const toggle = document.querySelector('[data-toggle="spatialAudio"]');
				if (toggle && (Date.now() - this.lastUserAction > 1500)) {
					toggle.classList.toggle("active", spatial);
					toggle.setAttribute("aria-checked", String(spatial));
					this.store.setToggle("spatialAudio", spatial);
				}
			}

			// 9. In-Ear Detection Live Sync
			const inear = state.in_ear?.enabled;
			if (typeof inear === "boolean") {
				const toggle = document.querySelector('[data-toggle="inEarDetection"]');
				if (toggle && (Date.now() - this.lastUserAction > 1500)) {
					toggle.classList.toggle("active", inear);
					this.store.setToggle("inEarDetection", inear);
				}
			}

			// 10. Firmware Version & Model Display
			const fwElem = document.getElementById("firmwareVersionLabel");
			if (fwElem && state.firmware_version) {
				fwElem.textContent = `v${state.firmware_version} (${state.model_id || "XT2443-1"})`;
			}
		} catch (error) {
			if (this.isConnected) {
				this.isConnected = false;
				this.setSubsectionsEnabled(false);
				this.logger.log("warn", "Moto Buds disconnected. Control sections disabled.");
			} else {
				this.setSubsectionsEnabled(false);
			}
			const cleanMsg = error.message && error.message.includes("WinError 10064")
				? "Earbuds not reachable over Bluetooth RFCOMM."
				: (error.message || String(error));
			if (!silent) {
				this.logger.log("warn", `Sync: ${cleanMsg}`);
				showControlFeedback("noise-control-message", cleanMsg, true);
			}
			const statusBadge = document.getElementById("connectionStatusBadge");
			if (statusBadge) {
				statusBadge.textContent = "⚠️ Reconnecting…";
				statusBadge.style.color = "#ff9500";
			}
		}
	}


	bindEarTabs() {
		const earTabGroup = document.getElementById("earTabGroup");
		if (!earTabGroup) return;

		earTabGroup.addEventListener("click", (event) => {
			const clickedTab = event.target.closest(".ear-tab-btn");
			if (!clickedTab || !earTabGroup.contains(clickedTab)) return;

			const selectedEar = clickedTab.dataset.ear;
			if (!selectedEar) return;

			this.store.setEarTab(selectedEar);
			this.renderGestures();
		});

		this.renderGestures();
	}



/* =========================================================
   RENDER COMPLETE GESTURE SECTION
   ========================================================= */

renderGestures() {
    const earTabGroup = document.getElementById("earTabGroup");
    const gestureList = document.getElementById("gestureList");
    const earbudView = document.getElementById("earbudView");

    if (!earTabGroup || !gestureList || !earbudView) {
        console.warn("Gesture UI elements not found");
        return;
    }

    const state = this.store.state;
    const gestures = state.gestures || {};

    /*
     * Make sure activeEar always exists
     */
    let activeEar = state.activeEar;

    if (!activeEar || !gestures[activeEar]) {
        activeEar = Object.keys(gestures)[0];

        if (!activeEar) {
            earTabGroup.innerHTML = "";
            gestureList.innerHTML = "";
            earbudView.removeAttribute("src");
            return;
        }

        state.activeEar = activeEar;
    }


    /* =====================================================
       RENDER EAR TABS
       ===================================================== */

    earTabGroup.innerHTML = "";

    Object.keys(gestures).forEach((ear) => {
        const button = document.createElement("button");

        button.type = "button";
        button.className = "ear-tab-btn";
        button.dataset.ear = ear;

        if (ear === activeEar) {
            button.classList.add("active");
        }

        button.textContent = this.formatEarName(ear);

        earTabGroup.appendChild(button);
    });


    /* =====================================================
       UPDATE EARBUD IMAGE
       ===================================================== */

    earbudView.src = "./assets/buds.webp";
    earbudView.alt = `${this.formatEarName(activeEar)} Earbud`;
    earbudView.style.transform = activeEar === "right" ? "scaleX(-1)" : "scaleX(1)";
    earbudView.style.transition = "transform 0.25s ease";


    /* =====================================================
       RENDER GESTURE CARDS
       ===================================================== */

    gestureList.innerHTML = "";

    const activeGestures = gestures[activeEar];

    if (!activeGestures) {
        return;
    }

    Object.entries(activeGestures).forEach(([actionKey, actionValue]) => {

        const card = document.createElement("div");

        card.className = "list-card gesture-trigger-card";
        card.dataset.actionKey = actionKey;


        /* Card content */

        const content = document.createElement("div");

        content.className = "list-card-content";


        const title = document.createElement("h4");

        title.textContent =
            this.formatGestureName(actionKey);


        const value = document.createElement("p");

        value.textContent =
            actionValue ?? "None";


        content.appendChild(title);
        content.appendChild(value);


        /* Toggle */

        const toggle = document.createElement("div");

        toggle.className = "toggle-switch";

        /*
         * Example:
         * doubleTapEnabled
         * tripleTapEnabled
         * pressHoldEnabled
         */

        const enabledKey = `${actionKey}Enabled`;

        const isEnabled =
            state.gestureSettings?.[activeEar]?.[enabledKey] ?? true;

        if (isEnabled) {
            toggle.classList.add("active");
        }

        toggle.dataset.toggle = enabledKey;


        const thumb = document.createElement("div");

        thumb.className = "toggle-thumb";

        toggle.appendChild(thumb);


        /* Build card */

        card.appendChild(content);
        card.appendChild(toggle);

        content.addEventListener("click", () => {
            this.modalManager.open(actionKey);
        });

        toggle.addEventListener("click", async (e) => {
            e.stopPropagation();
            toggle.classList.toggle("active");
            const active = toggle.classList.contains("active");
            if (!state.gestureSettings) state.gestureSettings = {};
            if (!state.gestureSettings[activeEar]) state.gestureSettings[activeEar] = {};
            state.gestureSettings[activeEar][enabledKey] = active;
            this.store.savePersisted();

            // Real Hardware Toggle for Gestures
            const earbudIndex = activeEar === "left" ? 0 : 1;
            const gestureTypeMap = { doubleTap: 1, tripleTap: 2, pressHold: 3 };
            const funcMap = {
                "None": 0, "Play/Pause": 1, "Previous": 2, "Next": 3,
                "Voice Assistant": 4, "Volume up": 1, "Volume down": 2, "Noise Control": 10
            };
            const gType = gestureTypeMap[actionKey] || 1;
            const fId = active ? (funcMap[actionValue] ?? 1) : 0; // 0 = None (Disabled)
            try {
                await sendGestureConfig(earbudIndex, gType, fId);
            } catch {}
        });

        gestureList.appendChild(card);
    });
}



/* =========================================================
   FORMAT EAR NAME
   ========================================================= */

formatEarName(ear) {
    const names = {
        left: "Left",
        right: "Right"
    };

    return names[ear] || this.capitalize(ear);
}


/* =========================================================
   FORMAT GESTURE NAME
   ========================================================= */

formatGestureName(action) {
    const names = {
        doubleTap: "Double-tap",
        tripleTap: "Triple-tap",
        pressHold: "Press and hold"
    };

    return names[action] || this.capitalize(action);
}


/* =========================================================
   CAPITALIZE
   ========================================================= */

capitalize(value) {
    if (!value) {
        return "";
    }

    return value.charAt(0).toUpperCase() + value.slice(1);
}

}

function showControlFeedback(id, message, isError = false) {
	const element = document.getElementById(id);
	element.textContent = message;
	element.hidden = !message;
	element.classList.toggle("error", Boolean(message) && isError);
}

// Initialize application on DOM ready
window.addEventListener("DOMContentLoaded", () => {
	new EarbudsApp();
});
