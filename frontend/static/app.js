const form = document.querySelector("#predictorForm");
const locationInput = document.querySelector("#location");
const selectedLocationInput = document.querySelector("#selectedLocation");
const suggestionsBox = document.querySelector("#locationSuggestions");
const locationHint = document.querySelector("#locationHint");
const predictButton = document.querySelector("#predictButton");
const emptyState = document.querySelector("#emptyState");
const resultContent = document.querySelector("#resultContent");
const resultLocation = document.querySelector("#resultLocation");
const resultPrice = document.querySelector("#resultPrice");
const resultRupees = document.querySelector("#resultRupees");
const resultModel = document.querySelector("#resultModel");
const resultNote = document.querySelector("#resultNote");
const trendEmpty = document.querySelector("#trendEmpty");
const trendContent = document.querySelector("#trendContent");
const trendLocation = document.querySelector("#trendLocation");
const trendPosition = document.querySelector("#trendPosition");
const trendBadge = document.querySelector("#trendBadge");
const trendMeter = document.querySelector("#trendMeter");
const locationRate = document.querySelector("#locationRate");
const globalRate = document.querySelector("#globalRate");
const trendSummary = document.querySelector("#trendSummary");
const compareButton = document.querySelector("#compareButton");
const compareHint = document.querySelector("#compareHint");
const comparisonEmpty = document.querySelector("#comparisonEmpty");
const comparisonTableWrap = document.querySelector("#comparisonTableWrap");
const comparisonRows = document.querySelector("#comparisonRows");
const comparisonLocationFields = document.querySelectorAll(".compare-location-field");
const budgetButton = document.querySelector("#budgetButton");
const budgetCrInput = document.querySelector("#budgetCr");
const budgetLimitInput = document.querySelector("#budgetLimit");
const budgetHint = document.querySelector("#budgetHint");
const budgetEmpty = document.querySelector("#budgetEmpty");
const budgetTableWrap = document.querySelector("#budgetTableWrap");
const budgetRows = document.querySelector("#budgetRows");
const similarEmpty = document.querySelector("#similarEmpty");
const similarTableWrap = document.querySelector("#similarTableWrap");
const similarRows = document.querySelector("#similarRows");
const similarHint = document.querySelector("#similarHint");
// CHARTS MODULE START: chart element references.
const bhkMedianChartCanvas = document.querySelector("#bhkMedianChart");
const topLocationRateChartCanvas = document.querySelector("#topLocationRateChart");
const locationComparisonChartCanvas = document.querySelector("#locationComparisonChart");
// CHARTS MODULE END

const API_BASE_URL = (window.API_BASE_URL || "").replace(/\/$/, "");
const activeControllers = new Map();
// CHARTS MODULE START: chart instances.
let bhkMedianChart = null;
let topLocationRateChart = null;
let locationComparisonChart = null;
// CHARTS MODULE END

function apiUrl(path) {
  return `${API_BASE_URL}${path}`;
}

function apiFetch(path, options) {
  return fetch(apiUrl(path), options);
}

document.querySelectorAll("[data-api-src]").forEach((element) => {
  element.src = apiUrl(element.dataset.apiSrc);
});

function formatRupees(value) {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(value);
}

function setLocationMessage(message, isError = false) {
  locationHint.textContent = message;
  locationHint.classList.toggle("error", isError);
}

function closeSuggestionBox(input, suggestionsElement) {
  suggestionsElement.classList.remove("open");
  suggestionsElement.innerHTML = "";
  input.setAttribute("aria-expanded", "false");
}

function closeSuggestions() {
  closeSuggestionBox(locationInput, suggestionsBox);
}

function selectLocation(location) {
  locationInput.value = location;
  selectedLocationInput.value = location;
  setLocationMessage(`${location} selected.`);
  closeSuggestions();
}

function renderSuggestionList({ locations, input, hiddenInput, suggestionsElement, onSelect, onEmpty }) {
  suggestionsElement.innerHTML = "";

  if (!locations.length) {
    closeSuggestionBox(input, suggestionsElement);
    onEmpty();
    return;
  }

  const fragment = document.createDocumentFragment();
  locations.forEach((location) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "suggestion-item";
    button.setAttribute("role", "option");
    button.textContent = location;
    button.addEventListener("click", () => {
      input.value = location;
      hiddenInput.value = location;
      closeSuggestionBox(input, suggestionsElement);
      onSelect(location);
    });
    fragment.appendChild(button);
  });

  suggestionsElement.appendChild(fragment);
  suggestionsElement.classList.add("open");
  input.setAttribute("aria-expanded", "true");
}

function renderSuggestions(locations) {
  renderSuggestionList({
    locations,
    input: locationInput,
    hiddenInput: selectedLocationInput,
    suggestionsElement: suggestionsBox,
    onSelect: (location) => setLocationMessage(`${location} selected.`),
    onEmpty: () => setLocationMessage("No matching dataset location found.", true),
  });
}

async function fetchLocationSuggestions(query, controllerKey = "main") {
  const currentController = activeControllers.get(controllerKey);
  if (currentController) {
    currentController.abort();
  }

  const controller = new AbortController();
  activeControllers.set(controllerKey, controller);
  const params = new URLSearchParams({ q: query, limit: "8" });
  const response = await apiFetch(`/locations?${params.toString()}`, {
    signal: controller.signal,
  });

  if (!response.ok) {
    throw new Error("Unable to fetch locations");
  }

  const data = await response.json();
  return data.locations || [];
}

let searchTimer = null;
locationInput.addEventListener("input", () => {
  const query = locationInput.value.trim();
  selectedLocationInput.value = "";

  window.clearTimeout(searchTimer);

  if (query.length < 2) {
    closeSuggestions();
    setLocationMessage("Type at least 2 characters to search dataset locations.");
    return;
  }

  searchTimer = window.setTimeout(async () => {
    try {
      const locations = await fetchLocationSuggestions(query);
      renderSuggestions(locations);
    } catch (error) {
      if (error.name !== "AbortError") {
        setLocationMessage("Location suggestions are unavailable right now.", true);
      }
    }
  }, 180);
});

locationInput.addEventListener("focus", () => {
  if (locationInput.value.trim().length >= 2 && suggestionsBox.children.length) {
    suggestionsBox.classList.add("open");
  }
});

document.addEventListener("click", (event) => {
  if (!event.target.closest(".location-field")) {
    closeSuggestions();
  }

  comparisonLocationFields.forEach((field) => {
    if (!field.contains(event.target)) {
      closeSuggestionBox(
        field.querySelector(".compare-location-input"),
        field.querySelector(".compare-suggestions")
      );
    }
  });
});

function showResult(data) {
  emptyState.classList.add("hidden");
  resultContent.classList.remove("hidden");
  resultLocation.textContent = data.normalized_location;
  resultPrice.textContent = `Rs ${data.predicted_price_cr} Cr`;
  resultRupees.textContent = formatRupees(data.predicted_price);
  resultModel.textContent = `Model: ${data.model}`;
  resultNote.textContent = data.note;
  showTrend(data.normalized_location, data.insight);
}

function formatRate(value) {
  return `${formatRupees(value)}/sqft`;
}

// CHARTS MODULE START: reusable chart helpers and EDA chart loading.
function formatCrores(value) {
  return `Rs ${(Number(value) / 10_000_000).toFixed(2)} Cr`;
}

function canRenderCharts() {
  return typeof Chart !== "undefined";
}

function makeChartOptions({ horizontal = false, valueFormatter = (value) => value } = {}) {
  return {
    indexAxis: horizontal ? "y" : "x",
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: { display: false },
      tooltip: {
        callbacks: {
          label: (context) => valueFormatter(context.raw),
        },
      },
    },
    scales: {
      x: {
        grid: { color: "rgba(23, 33, 29, 0.08)" },
        ticks: {
          color: "#68736f",
          callback: horizontal ? valueFormatter : undefined,
        },
      },
      y: {
        grid: { color: "rgba(23, 33, 29, 0.08)" },
        ticks: {
          color: "#68736f",
          callback: horizontal ? undefined : valueFormatter,
        },
      },
    },
  };
}

async function loadDatasetCharts() {
  if (!canRenderCharts() || !bhkMedianChartCanvas || !topLocationRateChartCanvas) {
    return;
  }

  const response = await apiFetch("/chart-data");
  if (!response.ok) {
    throw new Error("Unable to load chart data");
  }
  const data = await response.json();

  const bhkData = data.bhk_median_price || [];
  bhkMedianChart?.destroy();
  bhkMedianChart = new Chart(bhkMedianChartCanvas, {
    type: "bar",
    data: {
      labels: bhkData.map((item) => item.bhk_type),
      datasets: [{
        data: bhkData.map((item) => item.median_price),
        backgroundColor: "#0f8b6f",
        borderRadius: 6,
      }],
    },
    options: makeChartOptions({ valueFormatter: formatCrores }),
  });

  const topLocations = data.top_locations_by_rate || [];
  topLocationRateChart?.destroy();
  topLocationRateChart = new Chart(topLocationRateChartCanvas, {
    type: "bar",
    data: {
      labels: topLocations.map((item) => item.location),
      datasets: [{
        data: topLocations.map((item) => item.price_per_sqft),
        backgroundColor: "#d75a4a",
        borderRadius: 6,
      }],
    },
    options: makeChartOptions({
      horizontal: true,
      valueFormatter: (value) => `${formatRupees(value)}/sqft`,
    }),
  });
}

function renderLocationComparisonChart(results) {
  if (!canRenderCharts() || !locationComparisonChartCanvas || !results.length) {
    return;
  }

  locationComparisonChart?.destroy();
  locationComparisonChart = new Chart(locationComparisonChartCanvas, {
    type: "bar",
    data: {
      labels: results.map((result) => result.location),
      datasets: [{
        data: results.map((result) => result.predicted_price),
        backgroundColor: "#0f8b6f",
        borderRadius: 6,
      }],
    },
    options: makeChartOptions({ valueFormatter: formatCrores }),
  });
}

loadDatasetCharts().catch(() => {});
// CHARTS MODULE END

function getSelectedComparisonLocations() {
  return Array.from(comparisonLocationFields)
    .map((field) => field.querySelector(".compare-selected-location").value.trim())
    .filter(Boolean);
}

function setComparisonMessage(message, isError = false) {
  compareHint.textContent = message;
  compareHint.classList.toggle("error", isError);
}

function setBudgetMessage(message, isError = false) {
  budgetHint.textContent = message;
  budgetHint.classList.toggle("error", isError);
}

function setSimilarMessage(message, isError = false) {
  similarHint.textContent = message;
  similarHint.classList.toggle("error", isError);
}

function renderComparison(results) {
  comparisonRows.innerHTML = "";
  renderLocationComparisonChart(results);

  results.forEach((result) => {
    const row = document.createElement("tr");
    const signal = result.insight?.summary || "Market signal unavailable.";
    const label = result.label || "-";

    const locationCell = document.createElement("td");
    const locationName = document.createElement("strong");
    const locationTrend = document.createElement("span");
    locationName.textContent = result.location;
    locationTrend.textContent = `${result.insight?.position || "near"} baseline`;
    locationCell.append(locationName, locationTrend);

    const priceCell = document.createElement("td");
    const priceCr = document.createElement("span");
    priceCell.textContent = formatRupees(result.predicted_price);
    priceCr.textContent = `Rs ${result.predicted_price_cr} Cr`;
    priceCell.appendChild(priceCr);

    const rateCell = document.createElement("td");
    rateCell.textContent = formatRate(result.insight?.location_price_per_sqft || 0);

    const signalCell = document.createElement("td");
    signalCell.textContent = signal;

    const labelCell = document.createElement("td");
    labelCell.textContent = label;

    row.append(locationCell, priceCell, rateCell, signalCell, labelCell);
    comparisonRows.appendChild(row);
  });

  comparisonEmpty.classList.add("hidden");
  comparisonTableWrap.classList.remove("hidden");
}

function renderBudgetResults(results) {
  budgetRows.innerHTML = "";

  results.forEach((result) => {
    const row = document.createElement("tr");
    const locationCell = document.createElement("td");
    const locationName = document.createElement("strong");
    const locationTrend = document.createElement("span");
    locationName.textContent = result.location;
    locationTrend.textContent = `${result.insight?.position || "near"} baseline`;
    locationCell.append(locationName, locationTrend);

    const priceCell = document.createElement("td");
    const priceCr = document.createElement("span");
    priceCell.textContent = formatRupees(result.predicted_price);
    priceCr.textContent = `Rs ${result.predicted_price_cr} Cr`;
    priceCell.appendChild(priceCr);

    const gapCell = document.createElement("td");
    const gapAmount = document.createElement("span");
    const isUnderBudget = result.budget_difference >= 0;
    gapCell.textContent = isUnderBudget ? "Savings" : "Over budget";
    gapAmount.textContent = formatRupees(Math.abs(result.budget_difference));
    gapCell.appendChild(gapAmount);

    const signalCell = document.createElement("td");
    signalCell.textContent = result.insight?.summary || "Market signal unavailable.";

    const fitCell = document.createElement("td");
    fitCell.textContent = result.fit;
    fitCell.dataset.fit = result.fit;

    row.append(locationCell, priceCell, gapCell, signalCell, fitCell);
    budgetRows.appendChild(row);
  });

  budgetEmpty.classList.toggle("hidden", results.length > 0);
  budgetTableWrap.classList.toggle("hidden", results.length === 0);
}

function renderSimilarProperties(results) {
  similarRows.innerHTML = "";

  results.forEach((property) => {
    const row = document.createElement("tr");

    const propertyCell = document.createElement("td");
    const propertyTitle = document.createElement("strong");
    const propertyLocation = document.createElement("span");
    propertyTitle.textContent = property.title;
    propertyLocation.textContent = property.location;
    propertyCell.append(propertyTitle, propertyLocation);

    const priceCell = document.createElement("td");
    const priceCr = document.createElement("span");
    priceCell.textContent = formatRupees(property.price_num);
    priceCr.textContent = `Rs ${property.price_cr} Cr`;
    priceCell.appendChild(priceCr);

    const areaCell = document.createElement("td");
    areaCell.textContent = `${property.area_num} sqft`;
    const originalArea = document.createElement("span");
    originalArea.textContent = property.area;
    areaCell.appendChild(originalArea);

    const detailsCell = document.createElement("td");
    const society = document.createElement("span");
    detailsCell.textContent = `${property.bhk_type || "Unknown"} | ${property.furnishing || "Unknown"}`;
    society.textContent = property.society || property.locality || "Dataset listing";
    detailsCell.appendChild(society);

    const rateCell = document.createElement("td");
    rateCell.textContent = formatRate(property.price_per_sqft);

    const linkCell = document.createElement("td");
    if (property.property_url && property.property_url.startsWith("http")) {
      const link = document.createElement("a");
      link.className = "property-link";
      link.href = property.property_url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = "View";
      linkCell.appendChild(link);
    } else {
      linkCell.textContent = "-";
    }

    row.append(propertyCell, priceCell, areaCell, detailsCell, rateCell, linkCell);
    similarRows.appendChild(row);
  });

  similarEmpty.classList.toggle("hidden", results.length > 0);
  similarTableWrap.classList.toggle("hidden", results.length === 0);
}

async function loadSimilarProperties(payload) {
  setSimilarMessage("Finding comparable listings...");

  try {
    const response = await apiFetch("/similar-properties", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...payload, limit: 5 }),
    });
    const data = await response.json();

    if (!response.ok) {
      setSimilarMessage(data.error || "Similar listings are unavailable.", true);
      return;
    }

    renderSimilarProperties(data.results || []);
    if ((data.results || []).length) {
      setSimilarMessage("Available listings from the selected location are shown first.");
    } else {
      setSimilarMessage("No dataset listings found for this selected location.", true);
    }
  } catch (error) {
    setSimilarMessage("Could not reach the similar properties API.", true);
  }
}

function showTrend(location, insight) {
  if (!insight) {
    return;
  }

  const percent = insight.difference_percent;
  const meterWidth = Math.min(Math.abs(percent), 60) / 60 * 100;

  trendEmpty.classList.add("hidden");
  trendContent.classList.remove("hidden");
  trendLocation.textContent = location;
  trendPosition.textContent = insight.summary;
  trendBadge.textContent = `${percent > 0 ? "+" : ""}${percent}%`;
  trendBadge.dataset.position = insight.position;
  trendMeter.style.width = `${Math.max(meterWidth, 8)}%`;
  trendMeter.dataset.position = insight.position;
  locationRate.textContent = formatRate(insight.location_price_per_sqft);
  globalRate.textContent = formatRate(insight.global_price_per_sqft);
  trendSummary.textContent = `Difference: ${formatRate(Math.abs(insight.difference_per_sqft))} ${percent >= 0 ? "above" : "below"} baseline.`;
}

function showApiSuggestions(data) {
  const suggestions = data.location_suggestions || [];
  renderSuggestions(suggestions);
  setLocationMessage("Select one of these available locations before prediction.", true);
}

comparisonLocationFields.forEach((field) => {
  const input = field.querySelector(".compare-location-input");
  const hiddenInput = field.querySelector(".compare-selected-location");
  const suggestionsElement = field.querySelector(".compare-suggestions");
  const hint = field.querySelector(".field-hint");
  let compareSearchTimer = null;

  input.addEventListener("input", () => {
    const query = input.value.trim();
    hiddenInput.value = "";
    hint.classList.remove("error");
    window.clearTimeout(compareSearchTimer);

    if (query.length < 2) {
      closeSuggestionBox(input, suggestionsElement);
      hint.textContent = input.id === "compareLocation3"
        ? "Optional"
        : "Type at least 2 characters to search.";
      return;
    }

    compareSearchTimer = window.setTimeout(async () => {
      try {
        const locations = await fetchLocationSuggestions(query, input.id);
        renderSuggestionList({
          locations,
          input,
          hiddenInput,
          suggestionsElement,
          onSelect: (location) => {
            hint.textContent = `${location} selected.`;
            hint.classList.remove("error");
          },
          onEmpty: () => {
            hint.textContent = "No matching dataset location found.";
            hint.classList.add("error");
          },
        });
      } catch (error) {
        if (error.name !== "AbortError") {
          hint.textContent = "Location suggestions are unavailable right now.";
          hint.classList.add("error");
        }
      }
    }, 180);
  });

  input.addEventListener("focus", () => {
    if (input.value.trim().length >= 2 && suggestionsElement.children.length) {
      suggestionsElement.classList.add("open");
    }
  });
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();

  const selectedLocation = selectedLocationInput.value.trim();
  if (!selectedLocation) {
    setLocationMessage("Please select a location from the suggestions.", true);
    if (locationInput.value.trim().length >= 2) {
      const locations = await fetchLocationSuggestions(locationInput.value.trim());
      renderSuggestions(locations);
    }
    return;
  }

  const payload = {
    area: Number(document.querySelector("#area").value),
    location: selectedLocation,
    bhk_type: document.querySelector("#bhk_type").value,
    furnishing: document.querySelector("#furnishing").value,
    bathroom: Number(document.querySelector("#bathroom").value),
  };

  predictButton.classList.add("loading");
  predictButton.querySelector("span").textContent = "Predicting";

  try {
    const response = await apiFetch("/predict", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await response.json();

    if (!response.ok) {
      if (data.requires_location_selection) {
        showApiSuggestions(data);
      } else {
        setLocationMessage(data.error || "Prediction failed.", true);
      }
      return;
    }

    setLocationMessage(`${data.normalized_location} selected.`);
    showResult(data);
    loadSimilarProperties({
      ...payload,
      location: data.normalized_location,
    });
  } catch (error) {
    setLocationMessage("Could not reach the prediction API.", true);
  } finally {
    predictButton.classList.remove("loading");
    predictButton.querySelector("span").textContent = "Predict Price";
  }
});

compareButton.addEventListener("click", async () => {
  const locations = getSelectedComparisonLocations();

  if (locations.length < 2) {
    setComparisonMessage("Please select at least 2 locations from the suggestions.", true);
    return;
  }

  const payload = {
    area: Number(document.querySelector("#area").value),
    bhk_type: document.querySelector("#bhk_type").value,
    furnishing: document.querySelector("#furnishing").value,
    bathroom: Number(document.querySelector("#bathroom").value),
    locations,
  };

  compareButton.classList.add("loading");
  compareButton.textContent = "Comparing";

  try {
    const response = await apiFetch("/compare-locations", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await response.json();

    if (!response.ok) {
      setComparisonMessage(data.error || "Comparison failed.", true);
      return;
    }

    renderComparison(data.results || []);
    setComparisonMessage("Sorted from lowest predicted price to highest.");
  } catch (error) {
    setComparisonMessage("Could not reach the comparison API.", true);
  } finally {
    compareButton.classList.remove("loading");
    compareButton.textContent = "Compare";
  }
});

budgetButton.addEventListener("click", async () => {
  const budgetCr = Number(budgetCrInput.value);

  if (!budgetCr || budgetCr <= 0) {
    setBudgetMessage("Enter a budget greater than 0.", true);
    return;
  }

  const payload = {
    budget_cr: budgetCr,
    area: Number(document.querySelector("#area").value),
    bhk_type: document.querySelector("#bhk_type").value,
    furnishing: document.querySelector("#furnishing").value,
    bathroom: Number(document.querySelector("#bathroom").value),
    limit: Number(budgetLimitInput.value),
  };

  budgetButton.classList.add("loading");
  budgetButton.textContent = "Finding";

  try {
    const response = await apiFetch("/budget-finder", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await response.json();

    if (!response.ok) {
      setBudgetMessage(data.error || "Budget search failed.", true);
      return;
    }

    renderBudgetResults(data.results || []);
    if ((data.results || []).length) {
      setBudgetMessage("Closest affordable locations are shown first.");
    } else {
      setBudgetMessage("No locations found within 10% above this budget.", true);
    }
  } catch (error) {
    setBudgetMessage("Could not reach the budget finder API.", true);
  } finally {
    budgetButton.classList.remove("loading");
    budgetButton.textContent = "Find Locations";
  }
});
