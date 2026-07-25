const typedText = document.getElementById("typed-text");
const contextText = document.getElementById("context-text");
const suggestBtn = document.getElementById("suggest-btn");
const voiceBtn = document.getElementById("voice-btn");
const lastInferenceTime = document.getElementById("last-inference-time");
const clearBtn = document.getElementById("clear-btn");
const suggestionsList = document.getElementById("suggestions-list");
const suggestionStatus = document.getElementById("suggestion-status");
const serviceStatus = document.getElementById("service-status");
const serviceStatusValue = document.getElementById("service-status-value");
const modelNameValue = document.getElementById("model-name-value");
const gpuLayersValue = document.getElementById("gpu-layers-value");
const errorBanner = document.getElementById("error-banner");
const charCount = document.getElementById("char-count");
const choicesInput = document.getElementById("choices");
const candidateTokensInput = document.getElementById("candidate-tokens");
const candidateWordsInput = document.getElementById("candidate-words");
const tokenRecommendation = document.getElementById("token-recommendation");
const temperatureInput = document.getElementById("temperature");
const topPInput = document.getElementById("top-p");
const logprobPoolInput = document.getElementById("logprob-pool");
const autocompleteStrategyInput = document.getElementById("autocomplete-strategy");
const suggestOnSpacebarInput = document.getElementById("suggest-on-spacebar");
const voiceBackendInput = document.getElementById("voice-backend");
const infrastructureMetrics = document.getElementById("infrastructure-metrics");
const refreshInfrastructureBtn = document.getElementById("refresh-infrastructure-btn");
const composeTab = document.getElementById("compose-tab");
const contextsTab = document.getElementById("contexts-tab");
const composeTabButton = document.getElementById("compose-tab-button");
const contextsTabButton = document.getElementById("contexts-tab-button");
const contextPresetSelect = document.getElementById("context-preset-select");
const contextPresetName = document.getElementById("context-preset-name");
const contextPresetText = document.getElementById("context-preset-text");
const useContextPresetBtn = document.getElementById("use-context-preset-btn");
const saveContextPresetBtn = document.getElementById("save-context-preset-btn");
const activeContextLabel = document.getElementById("active-context-label");
let requestId = 0;
let lastSuggestionRequestText = "";
let contextPresets = [];
let lastSpokenText = "";
let speakBuffer = "";
let activeAudio = null;
let voicePlaybackId = 0;

function showTab(name) {
  const contextsVisible = name === "contexts";
  composeTab.hidden = contextsVisible;
  contextsTab.hidden = !contextsVisible;
  composeTabButton.classList.toggle("is-active", !contextsVisible);
  contextsTabButton.classList.toggle("is-active", contextsVisible);
  composeTabButton.setAttribute("aria-selected", String(!contextsVisible));
  contextsTabButton.setAttribute("aria-selected", String(contextsVisible));
}

function selectedContextPreset() {
  return contextPresets.find((item) => item.name === contextPresetSelect.value);
}

function renderContextPresets() {
  const selected = contextPresetSelect.value;
  contextPresetSelect.innerHTML = '<option value="">Select a preset</option>';
  contextPresets.forEach((preset) => {
    const option = document.createElement("option");
    option.value = preset.name;
    option.textContent = preset.name;
    contextPresetSelect.appendChild(option);
  });
  contextPresetSelect.value = contextPresets.some((item) => item.name === selected) ? selected : "";
}

async function loadContextPresets() {
  const response = await fetch("/contexts");
  if (!response.ok) throw new Error(`Could not load contexts (${response.status}).`);
  const data = await response.json();
  contextPresets = data.contexts || [];
  renderContextPresets();
}

function copySelectedContextToCompose() {
  const preset = selectedContextPreset();
  if (!preset) return;
  contextText.value = preset.text;
  activeContextLabel.textContent = `• ${preset.name}`;
  showTab("compose");
}

async function saveContextPreset() {
  const name = contextPresetName.value.trim();
  const text = contextPresetText.value.trim();
  if (!name || !text) {
    setError("Enter a preset name and context before saving.");
    return;
  }
  const response = await fetch(`/contexts/${encodeURIComponent(name)}`, {
    method: "PUT",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ name, text }),
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    setError(error.detail || "Could not save the context preset.");
    return;
  }
  await loadContextPresets();
  contextPresetSelect.value = name;
  setError("");
}

function updateCount() {
  const count = typedText.value.length;
  charCount.textContent = `${count} ${count === 1 ? "character" : "characters"}`;
}

function updateTokenRecommendation() {
  const words = Math.max(1, Math.round(numberValue(candidateWordsInput, 1)));
  const tokens = Math.max(1, Math.round(numberValue(candidateTokensInput, 1)));
  const recommended = Math.max(2, Math.ceil(words * 1.5));
  const high = recommended + 2;
  let message = `For ${words} ${words === 1 ? "word" : "words"}, about ${recommended} tokens is usually enough.`;
  let isWarning = false;

  if (tokens < recommended) {
    message += ` Current ${tokens} may truncate suggestions.`;
    isWarning = true;
  } else if (tokens > high) {
    message += ` Current ${tokens} may add latency.`;
    isWarning = true;
  } else {
    message += ` Current ${tokens} looks balanced.`;
  }

  tokenRecommendation.textContent = message;
  tokenRecommendation.classList.toggle("is-warning", isWarning);
}

function setError(message) {
  errorBanner.textContent = message || "";
  errorBanner.style.display = message ? "block" : "none";
}

function setLoading(isLoading) {
  suggestBtn.disabled = isLoading;
  suggestionsList.classList.toggle("loading", isLoading);
  suggestionStatus.textContent = isLoading ? "Predicting..." : "Ready";
}

function stopVoice() {
  voicePlaybackId += 1;
  window.speechSynthesis?.cancel();
  if (activeAudio) {
    URL.revokeObjectURL(activeAudio.src);
    activeAudio.pause();
    activeAudio = null;
  }
  voiceBtn.textContent = "Speak";
  voiceBtn.setAttribute("aria-pressed", "false");
}

function speakInBrowser(text) {
  if (!("speechSynthesis" in window)) {
    throw new Error("Browser text-to-speech is not available.");
  }
  window.speechSynthesis.cancel();
  const playbackId = ++voicePlaybackId;
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.onend = () => {
    if (playbackId === voicePlaybackId) stopVoice();
  };
  utterance.onerror = () => {
    if (playbackId === voicePlaybackId) stopVoice();
  };
  voiceBtn.textContent = "Stop speaking";
  voiceBtn.setAttribute("aria-pressed", "true");
  window.speechSynthesis.speak(utterance);
}

function nextSpeakBuffer(currentText) {
  if (currentText === lastSpokenText && speakBuffer) {
    return speakBuffer;
  }
  if (currentText.startsWith(lastSpokenText)) {
    const appendedText = currentText.slice(lastSpokenText.length).trim();
    if (appendedText) {
      speakBuffer = appendedText;
      return appendedText;
    }
  }
  // An edit or deletion may be a correction, so speak the whole revised text.
  speakBuffer = currentText;
  return currentText;
}

function resetSpeechBuffer() {
  lastSpokenText = "";
  speakBuffer = "";
}

async function playAudio(audio) {
  const playbackId = ++voicePlaybackId;
  const audioURL = audio.src;
  activeAudio = audio;
  audio.onended = () => {
    URL.revokeObjectURL(audioURL);
    if (playbackId === voicePlaybackId) stopVoice();
  };
  audio.onerror = () => {
    URL.revokeObjectURL(audioURL);
    if (playbackId === voicePlaybackId) stopVoice();
  };
  voiceBtn.textContent = "Stop speaking";
  voiceBtn.setAttribute("aria-pressed", "true");
  await audio.play();
}

async function speakTypedText() {
  const currentText = typedText.value.trim();
  if (!currentText) {
    setError("Enter typed text before speaking.");
    return;
  }
  if (voiceBtn.getAttribute("aria-pressed") === "true") {
    stopVoice();
    return;
  }
  const text = nextSpeakBuffer(currentText);

  setError("");
  voiceBtn.disabled = true;
  try {
    const response = await fetch("/voice", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ text, backend: voiceBackendInput.value }),
    });
    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(error.detail || `Voice request failed with ${response.status}`);
    }
    const contentType = response.headers.get("content-type") || "";
    if (contentType.includes("application/json")) {
      const data = await response.json();
      if (data.backend !== "browser") {
        throw new Error("Voice service did not return playable audio.");
      }
      lastSpokenText = currentText;
      speakInBrowser(data.text);
      return;
    }
    const audio = new Audio(URL.createObjectURL(await response.blob()));
    await playAudio(audio);
    lastSpokenText = currentText;
  } catch (error) {
    stopVoice();
    setError(error.message || "Unable to generate voice output.");
  } finally {
    voiceBtn.disabled = false;
  }
}

async function checkHealth() {
  try {
    const response = await fetch("/health");
    const data = await response.json();
    const statusText = titleCase(data.status || "unknown");
    const modelName = data.model ? basename(data.model) : data.backend || "Unknown";
    const gpuLayerText = formatGpuLayers(data);
    serviceStatusValue.textContent = statusText;
    serviceStatusValue.classList.toggle("is-ok", data.status === "ok");
    serviceStatusValue.classList.toggle("is-error", data.status !== "ok");
    modelNameValue.textContent = modelName;
    gpuLayersValue.textContent = gpuLayerText;
    serviceStatus.title = [
      `Service status: ${statusText}`,
      data.backend ? `Backend: ${data.backend}` : "",
      data.model ? `Model: ${data.model}` : "",
      `GPU layers: ${gpuLayerText}`,
      typeof data.model_layers === "number" ? `Model layers: ${data.model_layers}` : "",
      typeof data.gpu_offload_supported === "boolean"
        ? `GPU offload supported: ${data.gpu_offload_supported ? "yes" : "no"}`
        : "",
    ]
      .filter(Boolean)
      .join(" / ");
    renderInfrastructure(data.infrastructure);
  } catch {
    serviceStatusValue.textContent = "Unavailable";
    serviceStatusValue.classList.remove("is-ok");
    serviceStatusValue.classList.add("is-error");
    modelNameValue.textContent = "Unknown";
    gpuLayersValue.textContent = "Unknown";
    serviceStatus.title = "Service status: Unavailable";
    renderInfrastructure(null);
  }
}

function renderInfrastructure(infrastructure) {
  infrastructureMetrics.innerHTML = "";
  if (!infrastructure) {
    appendInfrastructureMetric("Status", "Unavailable");
    return;
  }
  appendInfrastructureMetric("Model file", formatBytes(infrastructure.model_file_bytes));
  appendInfrastructureMetric("Model weights resident in RAM", formatBytes(infrastructure.model_mapped_resident_ram_bytes));
  appendInfrastructureMetric("Synarmo process RAM", formatBytes(infrastructure.process_resident_ram_bytes));
  appendInfrastructureMetric("KV tokens (last evaluation)", formatTokenUsage(infrastructure));
  const architecture = infrastructure.model_architecture || {};
  appendInfrastructureMetric("Model architecture", formatValue(architecture.architecture));
  appendInfrastructureMetric("Sequence length (n_ctx)", formatValue(architecture.sequence_length));
  appendInfrastructureMetric("Trained sequence length", formatValue(architecture.trained_sequence_length));
  appendInfrastructureMetric("Vocabulary size", formatValue(architecture.vocabulary_size));
  appendInfrastructureMetric("Hidden dimension", formatValue(architecture.hidden_dimension));
  appendInfrastructureMetric("Attention heads", formatValue(architecture.attention_heads));
  appendInfrastructureMetric("Key/value attention heads", formatValue(architecture.key_value_attention_heads));
  appendInfrastructureMetric("Transformer layers", formatValue(architecture.layers));
  const gpu = infrastructure.gpu || {};
  if (gpu.available) {
    appendInfrastructureMetric("Synarmo GPU VRAM", formatBytes(gpu.process_memory_bytes));
    appendInfrastructureMetric("GPU device VRAM", `${formatBytes(gpu.device_memory_used_bytes)} / ${formatBytes(gpu.device_memory_total_bytes)}`);
    appendInfrastructureMetric("GPU device utilization", formatPercent(gpu.device_utilization_pct));
  } else {
    appendInfrastructureMetric("NVIDIA GPU telemetry", gpu.reason || "Unavailable");
  }
}

function appendInfrastructureMetric(label, value) {
  const item = document.createElement("div");
  const term = document.createElement("dt");
  const description = document.createElement("dd");
  term.textContent = label;
  description.textContent = value;
  item.append(term, description);
  infrastructureMetrics.appendChild(item);
}

function formatBytes(value) {
  if (typeof value !== "number" || value < 0) return "Unavailable";
  const units = ["B", "KiB", "MiB", "GiB", "TiB"];
  let amount = value;
  let unit = 0;
  while (amount >= 1024 && unit < units.length - 1) { amount /= 1024; unit += 1; }
  return `${amount.toFixed(unit === 0 ? 0 : 1)} ${units[unit]}`;
}

function formatTokenUsage(infrastructure) {
  const { kv_cache_tokens_current: current, kv_cache_tokens_max: maximum } = infrastructure;
  if (typeof current !== "number" || typeof maximum !== "number") return "Unavailable";
  const utilization = infrastructure.kv_cache_utilization_pct;
  const suffix = typeof utilization === "number" ? ` (${utilization.toFixed(1)}%)` : "";
  return `${current} / ${maximum}${suffix}`;
}

function formatPercent(value) {
  return typeof value === "number" ? `${value}%` : "Unavailable";
}

function formatValue(value) {
  return value === null || value === undefined || value === "" ? "Unavailable" : String(value);
}

async function fetchSuggestions(textOverride) {
  const text = textOverride ?? typedText.value;
  const requestText = text.trimEnd();
  if (!requestText.trim()) {
    suggestionsList.innerHTML = '<div class="muted">Enter typed text to get suggestions.</div>';
    return;
  }

  const currentRequest = ++requestId;
  let completedStrategy = "";
  let fallbackReason = "";
  const inferenceStartedAt = performance.now();
  lastSuggestionRequestText = requestText;
  setError("");
  setLoading(true);
  try {
    const response = await fetch("/evaluate/autocomplete", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({
        text: requestText,
        contexts: [contextText.value.trim() || ""],
        choices: numberValue(choicesInput, 3),
        candidate_tokens: numberValue(candidateTokensInput, 5),
        candidate_words: numberValue(candidateWordsInput, 1),
        temperature: numberValue(temperatureInput, 0.5),
        top_p: numberValue(topPInput, 0.95),
        logprob_pool: numberValue(logprobPoolInput, 24),
        strategy: autocompleteStrategyInput.value,
      }),
    });
    if (!response.ok) {
      throw new Error(`Request failed with ${response.status}`);
    }
    const data = await response.json();
    if (currentRequest !== requestId) {
      return;
    }
    const firstResult = (data.results || [])[0] || {};
    const inferenceMs = typeof data.inference_ms === "number"
      ? data.inference_ms
      : performance.now() - inferenceStartedAt;
    const totalMs = performance.now() - inferenceStartedAt;
    lastInferenceTime.textContent = `Last inference: ${inferenceMs.toFixed(1)} ms · total: ${totalMs.toFixed(1)} ms`;
    completedStrategy = firstResult.strategy || "sequential";
    fallbackReason = firstResult.fallback_reason || "";
    const candidates = firstResult.candidates || [];
    renderSuggestions(
      candidates.map((candidate) => candidate.text),
      candidates.map((candidate) => candidate.logprob)
    );
  } catch (error) {
    if (currentRequest === requestId) {
      suggestionsList.innerHTML = '<div class="muted">No suggestions available.</div>';
      setError(error.message || "Unable to fetch suggestions.");
    }
  } finally {
    if (currentRequest === requestId) {
      setLoading(false);
      if (completedStrategy) {
        suggestionStatus.textContent = fallbackReason
          ? `Sequential fallback: ${fallbackReason}`
          : completedStrategy === "batch_speculative"
          ? "Batch speculative"
          : "Sequential";
        suggestionStatus.title = fallbackReason;
      }
    }
  }
}

function renderSuggestions(suggestions, scores) {
  if (!suggestions.length) {
    suggestionsList.innerHTML = '<div class="muted">No suggestions returned.</div>';
    return;
  }

  suggestionsList.innerHTML = "";
  suggestions.forEach((suggestion, index) => {
    const button = document.createElement("button");
    button.className = "suggestion-button";
    button.type = "button";
    button.innerHTML = `
      <span class="suggestion-text">${escapeHtml(suggestion)}</span>
      <span class="suggestion-score">${formatProbability(scores[index])}</span>
    `;
    button.addEventListener("click", () => applySuggestion(suggestion));
    suggestionsList.appendChild(button);
  });
}

function applySuggestion(suggestion) {
  const nextText = appendCandidate(typedText.value, suggestion);
  if (nextText === typedText.value) {
    return;
  }
  typedText.value = nextText;
  updateCount();
  typedText.focus();
  fetchSuggestions();
}

function appendCandidate(typedTextValue, candidate) {
  if (!candidate) {
    return typedTextValue;
  }
  if (!typedTextValue || /[\s]$/.test(typedTextValue)) {
    return typedTextValue + candidate;
  }
  if (/^['",.;:!?]/.test(candidate)) {
    return typedTextValue + candidate;
  }
  return `${typedTextValue} ${candidate}`;
}

function maybeSuggestAfterSpace(event) {
  updateCount();
  if (!suggestOnSpacebarInput.checked || event.inputType !== "insertText" || event.data !== " ") {
    return;
  }

  const textBeforeSpace = typedText.value.trimEnd();
  if (!textBeforeSpace || textBeforeSpace === lastSuggestionRequestText) {
    return;
  }
  if (!/\S$/.test(textBeforeSpace) || !/\S+\s*$/.test(textBeforeSpace)) {
    return;
  }

  fetchSuggestions(textBeforeSpace);
}

function formatProbability(score) {
  if (typeof score !== "number") {
    return "";
  }
  const probability = Math.exp(score) * 100;
  if (!Number.isFinite(probability)) {
    return "";
  }
  return `${probability.toFixed(probability >= 10 ? 0 : 1)}%`;
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function numberValue(input, fallback) {
  const value = Number(input.value);
  return Number.isFinite(value) ? value : fallback;
}

function basename(path) {
  return String(path).split(/[\\/]/).filter(Boolean).pop() || String(path);
}

function formatGpuLayers(data) {
  if (data.requested_gpu_layers === "all") {
    return typeof data.model_layers === "number" ? `All (${data.model_layers})` : "All";
  }
  if (data.n_gpu_layers === 0) {
    return "CPU";
  }
  if (typeof data.requested_gpu_layers === "number") {
    return String(data.requested_gpu_layers);
  }
  if (typeof data.n_gpu_layers === "number") {
    return String(data.n_gpu_layers);
  }
  return "Unknown";
}

function titleCase(value) {
  const text = String(value);
  return text ? text.charAt(0).toUpperCase() + text.slice(1) : text;
}

suggestBtn.addEventListener("click", () => fetchSuggestions());
voiceBtn.addEventListener("click", speakTypedText);
clearBtn.addEventListener("click", () => {
  stopVoice();
  resetSpeechBuffer();
  typedText.value = "";
  suggestionsList.innerHTML = '<div class="muted">Type something to begin</div>';
  lastSuggestionRequestText = "";
  updateCount();
  setError("");
  typedText.focus();
});
typedText.addEventListener("input", maybeSuggestAfterSpace);
candidateWordsInput.addEventListener("input", updateTokenRecommendation);
candidateTokensInput.addEventListener("input", updateTokenRecommendation);
refreshInfrastructureBtn.addEventListener("click", checkHealth);
composeTabButton.addEventListener("click", () => showTab("compose"));
contextsTabButton.addEventListener("click", () => showTab("contexts"));
contextPresetSelect.addEventListener("change", () => {
  const preset = selectedContextPreset();
  contextPresetName.value = preset?.name || "";
  contextPresetText.value = preset?.text || "";
});
useContextPresetBtn.addEventListener("click", copySelectedContextToCompose);
saveContextPresetBtn.addEventListener("click", saveContextPreset);

updateCount();
updateTokenRecommendation();
checkHealth();
loadContextPresets().catch((error) => setError(error.message || "Could not load contexts."));
