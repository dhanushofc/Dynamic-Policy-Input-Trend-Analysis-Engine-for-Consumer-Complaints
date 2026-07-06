document.addEventListener("DOMContentLoaded", () => {
    // DOM Elements
    const complaintForm = document.getElementById("complaint-form");
    const complaintText = document.getElementById("complaint-text");
    const classificationResult = document.getElementById("classification-result");
    const resDept = document.getElementById("res-dept");
    const resCat = document.getElementById("res-cat");
    const resSev = document.getElementById("res-sev");
    
    const statTotal = document.getElementById("stat-total");
    const statAnomalies = document.getElementById("stat-anomalies");
    const statResolution = document.getElementById("stat-resolution");
    const statPending = document.getElementById("stat-pending");
    const resolutionProgress = document.getElementById("resolution-progress");
    
    const alertsTickerContainer = document.getElementById("alerts-ticker-container");
    const alertsTicker = document.getElementById("alerts-ticker");
    const complaintsTableBody = document.getElementById("complaints-table-body");
    const heatmapContainer = document.getElementById("heatmap-container");
    const btnSeed = document.getElementById("btn-seed");
    const btnExport = document.getElementById("btn-export");

    // Global chart reference
    let trendChart = null;

    // Global policy thresholds
    let zThreshold = 2.0;
    let minVolume = 3;

    // Config Colors matching CSS variables
    const deptColors = {
        "Banking": "#0ea5e9",
        "Telecom": "#ec4899",
        "E-commerce": "#a855f7",
        "Insurance": "#eab308",
        "Utilities": "#f97316"
    };

    const DEPARTMENTS = ["Banking", "Telecom", "E-commerce", "Insurance", "Utilities"];
    const CATEGORIES = ["Billing", "Fraud/Security", "Service Quality", "Delivery", "Privacy"];

    // Initialize Dashboard
    function init() {
        if (window.location.protocol === 'file:') {
            const warningBanner = document.getElementById("file-protocol-warning");
            if (warningBanner) {
                warningBanner.style.display = "block";
            }
        }
        refreshDashboard();
        
        // Form Submission
        complaintForm.addEventListener("submit", handleFormSubmit);
        
        // Seed Button
        btnSeed.addEventListener("click", handleSeedMockData);

        // Export Button
        btnExport.addEventListener("click", () => {
            window.location.href = "/api/export-csv";
        });

        // View All Toggle
        const viewAllLink = document.querySelector(".view-all-link");
        if (viewAllLink) {
            viewAllLink.addEventListener("click", (e) => {
                const wrapper = document.querySelector(".complaints-list-wrapper");
                if (wrapper) {
                    if (wrapper.style.maxHeight === "none") {
                        wrapper.style.maxHeight = "250px";
                        viewAllLink.innerText = "View All";
                    } else {
                        wrapper.style.maxHeight = "none";
                        viewAllLink.innerText = "Collapse";
                    }
                }
            });
        }

        // Policy Settings Slider Event Listeners
        const sliderZ = document.getElementById("slider-zscore");
        const sliderV = document.getElementById("slider-minvol");
        const valZ = document.getElementById("val-zscore");
        const valV = document.getElementById("val-minvol");

        if (sliderZ && sliderV) {
            sliderZ.addEventListener("input", (e) => {
                zThreshold = parseFloat(e.target.value);
                valZ.innerText = zThreshold.toFixed(1);
            });
            sliderZ.addEventListener("change", () => {
                fetchTrends();
            });

            sliderV.addEventListener("input", (e) => {
                minVolume = parseInt(e.target.value);
                valV.innerText = minVolume;
            });
            sliderV.addEventListener("change", () => {
                fetchTrends();
            });
        }

        // Real-Time Log Filter (Search Bar)
        const logSearch = document.getElementById("log-search");
        if (logSearch) {
            logSearch.addEventListener("input", (e) => {
                const val = e.target.value.toLowerCase();
                const rows = document.querySelectorAll("#complaints-table-body tr");
                rows.forEach(row => {
                    const text = row.innerText.toLowerCase();
                    row.style.display = text.includes(val) ? "" : "none";
                });
            });
        }
    }

    function refreshDashboard() {
        fetchStats();
        fetchComplaints();
        fetchTrends();
    }

    // API: Fetch stats and render KPIs
    async function fetchStats() {
        try {
            const response = await fetch("/api/dashboard-stats");
            const data = await response.json();
            
            statTotal.innerText = data.total;
            statPending.innerText = data.pending;
            
            // Resolution Rate calculation
            const rate = data.total > 0 ? Math.round((data.resolved / data.total) * 100) : 0;
            statResolution.innerText = `${rate}%`;
            resolutionProgress.style.width = `${rate}%`;
            
            renderHeatmap(data.heatmap);
        } catch (error) {
            console.error("Error fetching stats:", error);
        }
    }

    // API: Fetch recent complaints log
    async function fetchComplaints() {
        try {
            const response = await fetch("/api/complaints");
            const data = await response.json();
            
            complaintsTableBody.innerHTML = "";
            
            if (data.length === 0) {
                complaintsTableBody.innerHTML = `<tr><td colspan="6" style="text-align: center; color: var(--text-secondary);">No complaints ingested. Click Seed Mock Data to begin.</td></tr>`;
                return;
            }
            
            data.forEach(item => {
                const tr = document.createElement("tr");
                
                // Format Date
                const dateVal = item.timestamp.split(" ")[0];
                
                // Truncate text snippet
                const textSnippet = item.text.length > 55 ? `${item.text.substring(0, 52)}...` : item.text;
                
                // Resolve button if pending
                let actionBtn = "";
                if (item.status === "Pending") {
                    actionBtn = `<button class="btn-resolve" data-id="${item.id}">Resolve</button>`;
                } else {
                    actionBtn = `<span style="color: var(--color-low); font-size: 11px; font-weight: 600;">✓ Fixed</span>`;
                }

                tr.innerHTML = `
                    <td>${dateVal}</td>
                    <td class="snippet-text" title="${escapeHtml(item.text)}">${escapeHtml(textSnippet)}</td>
                    <td><span class="badge-dept badge-dept-${item.department.toLowerCase()}">${item.department}</span></td>
                    <td>${item.category}</td>
                    <td><span class="badge-sev badge-sev-${item.severity.toLowerCase()}">${item.severity}</span></td>
                    <td>${actionBtn}</td>
                `;
                
                // Event listener for resolve button
                const btn = tr.querySelector(".btn-resolve");
                if (btn) {
                    btn.addEventListener("click", () => resolveComplaint(item.id));
                }
                
                complaintsTableBody.appendChild(tr);
            });
        } catch (error) {
            console.error("Error fetching complaints:", error);
        }
    }

    // API: Fetch trends, render Chart and Anomalies ticker
    async function fetchTrends() {
        try {
            const response = await fetch(`/api/trends?z_threshold=${zThreshold}&min_volume=${minVolume}`);
            const data = await response.json();
            
            // 1. Anomaly Count and Ticker Banner
            const anomalies = data.anomalies || [];
            statAnomalies.innerText = anomalies.length;
            
            if (anomalies.length > 0) {
                alertsTickerContainer.style.display = "flex";
                alertsTicker.innerHTML = anomalies.map(a => 
                    `<span class="ticker-item">🚨 [${a.date}] ${a.message} (Score: ${a.z_score})</span>`
                ).join(" ");
            } else {
                alertsTickerContainer.style.display = "none";
            }
            
            // 2. Chart Rendering
            renderChart(data.trends, anomalies);
            
        } catch (error) {
            console.error("Error fetching trends:", error);
        }
    }

    // Chart.js Configuration
    function renderChart(trendData, anomalies) {
        if (typeof Chart === 'undefined') {
            console.warn("Chart.js is not loaded.");
            const chartContainer = document.querySelector(".chart-container");
            if (chartContainer) {
                chartContainer.innerHTML = `<div style="display:flex; align-items:center; justify-content:center; height:100%; font-size:12px; color:var(--text-secondary); border: 1px dashed var(--border-color); border-radius:8px;">⚠️ Offline / Chart.js CDN blocked. Time-series chart cannot be displayed.</div>`;
            }
            return;
        }
        // Collect dates and sort them
        const dates = Object.keys(trendData).sort();
        
        // Prepare datasets for each department
        const datasets = DEPARTMENTS.map(dept => {
            const counts = dates.map(date => trendData[date][dept] || 0);
            
            // Custom point configuration to highlight anomalies on the timeline
            const pointRadius = dates.map(date => {
                const hasAnomaly = anomalies.some(a => a.date === date && a.department === dept);
                return hasAnomaly ? 7 : 2; // Make anomaly nodes larger
            });
            
            const pointBackgroundColor = dates.map(date => {
                const hasAnomaly = anomalies.some(a => a.date === date && a.department === dept);
                return hasAnomaly ? "red" : deptColors[dept];
            });

            const pointBorderColor = dates.map(date => {
                const hasAnomaly = anomalies.some(a => a.date === date && a.department === dept);
                return hasAnomaly ? "white" : deptColors[dept];
            });

            return {
                label: dept,
                data: counts,
                borderColor: deptColors[dept],
                backgroundColor: deptColors[dept] + "1A", // 10% opacity for line shading if needed
                borderWidth: 2,
                tension: 0.35,
                pointRadius: pointRadius,
                pointHoverRadius: 9,
                pointBackgroundColor: pointBackgroundColor,
                pointBorderColor: pointBorderColor,
                pointBorderWidth: 1.5
            };
        });

        if (trendChart) {
            // Update existing chart to prevent canvas overlapping
            trendChart.data.labels = dates;
            trendChart.data.datasets = datasets;
            trendChart.update();
        } else {
            const ctx = document.getElementById("trendChart").getContext("2d");
            trendChart = new Chart(ctx, {
                type: "line",
                data: {
                    labels: dates,
                    datasets: datasets
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: {
                            position: "top",
                            labels: {
                                color: "hsl(220, 12%, 65%)",
                                font: { family: "Outfit", size: 11 }
                            }
                        },
                        tooltip: {
                            callbacks: {
                                label: function(context) {
                                    let label = context.dataset.label || '';
                                    if (label) label += ': ';
                                    label += context.parsed.y;
                                    
                                    // Check if point is an anomaly and add tooltip label
                                    const date = context.label;
                                    const dept = context.dataset.label;
                                    const isAnomaly = anomalies.some(a => a.date === date && a.department === dept);
                                    if (isAnomaly) {
                                        label += " [⚠️ POLICY ANOMALY SPIKE]";
                                    }
                                    return label;
                                }
                            }
                        }
                    },
                    scales: {
                        x: {
                            grid: { color: "hsl(220, 20%, 14%)" },
                            ticks: {
                                color: "hsl(220, 12%, 65%)",
                                font: { family: "Outfit", size: 10 },
                                maxTicksLimit: 10
                            }
                        },
                        y: {
                            grid: { color: "hsl(220, 20%, 14%)" },
                            ticks: {
                                color: "hsl(220, 12%, 65%)",
                                font: { family: "Outfit", size: 10 },
                                precision: 0
                            }
                        }
                    }
                }
            });
        }
    }

    // Custom Interactive SVG Heatmap Rendering
    function renderHeatmap(heatmapData) {
        // Pivot matrix data
        const matrix = {};
        DEPARTMENTS.forEach(dept => {
            matrix[dept] = {};
            CATEGORIES.forEach(cat => {
                matrix[dept][cat] = { count: 0, riskIndex: 0 };
            });
        });

        heatmapData.forEach(cell => {
            if (matrix[cell.department] && matrix[cell.department][cell.category]) {
                matrix[cell.department][cell.category] = {
                    count: cell.count,
                    riskIndex: cell.risk_index
                };
            }
        });

        // SVG parameters
        const margin = { top: 30, right: 20, bottom: 25, left: 95 };
        const cellW = 75;
        const cellH = 30;
        const width = margin.left + (CATEGORIES.length * cellW) + margin.right;
        const height = margin.top + (DEPARTMENTS.length * cellH) + margin.bottom;

        let svgHtml = `<svg class="heatmap-svg" viewBox="0 0 ${width} ${height}" xmlns="http://www.w3.org/2000/svg">`;

        // Column Labels (Categories)
        CATEGORIES.forEach((cat, colIdx) => {
            const x = margin.left + (colIdx * cellW) + (cellW / 2);
            const y = margin.top - 8;
            // Shorten category names if too long
            const labelText = cat === "Fraud/Security" ? "Fraud" : (cat === "Service Quality" ? "Service" : cat);
            svgHtml += `<text x="${x}" y="${y}" text-anchor="middle" fill="var(--text-secondary)" font-size="10" font-weight="600">${labelText}</text>`;
        });

        // Draw rows
        DEPARTMENTS.forEach((dept, rowIdx) => {
            const y = margin.top + (rowIdx * cellH);
            
            // Row Label (Department)
            svgHtml += `<text x="${margin.left - 10}" y="${y + (cellH / 2) + 4}" text-anchor="end" fill="var(--text-secondary)" font-size="11" font-weight="600">${dept}</text>`;

            CATEGORIES.forEach((cat, colIdx) => {
                const x = margin.left + (colIdx * cellW);
                const cell = matrix[dept][cat];
                
                // Color scaling based on Risk Index (average severity)
                // ponytail: simple mapping table over complex interpolation functions.
                let fillColor = "hsl(220, 20%, 13%)"; // default empty cell
                let textColor = "var(--text-secondary)";
                
                if (cell.count > 0) {
                    textColor = "white";
                    if (cell.riskIndex >= 3.2) {
                        fillColor = "hsl(350, 75%, 45%)"; // critical red
                    } else if (cell.riskIndex >= 2.5) {
                        fillColor = "hsl(18, 80%, 48%)"; // high orange
                    } else if (cell.riskIndex >= 1.7) {
                        fillColor = "hsl(40, 80%, 48%)"; // warning yellow
                    } else {
                        fillColor = "hsl(145, 60%, 38%)"; // low green
                    }
                }

                // Add grid cells
                svgHtml += `
                    <g class="heatmap-cell" 
                       onmouseover="window.updateHeatmapDetails('${dept}', '${cat}', ${cell.count}, ${cell.riskIndex})" 
                       onmouseout="window.resetHeatmapDetails()"
                       onclick="window.updateHeatmapDetails('${dept}', '${cat}', ${cell.count}, ${cell.riskIndex})">
                        <rect x="${x + 2}" y="${y + 2}" width="${cellW - 4}" height="${cellH - 4}" rx="4" fill="${fillColor}" stroke="var(--border-color)" stroke-width="0.5" />
                        <text x="${x + (cellW / 2)}" y="${y + (cellH / 2) + 4}" text-anchor="middle" fill="${textColor}" font-size="11" font-weight="700">${cell.count}</text>
                    </g>
                `;
            });
        });

        svgHtml += `</svg>`;
        heatmapContainer.innerHTML = svgHtml;
    }

    // API: Ingest & Classify Complaint
    async function handleFormSubmit(e) {
        e.preventDefault();
        const text = complaintText.value.trim();
        if (!text) return;

        try {
            const response = await fetch("/api/complaints", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ text })
            });
            const data = await response.json();
            
            // Show NLP output results locally in the form area
            classificationResult.style.display = "block";
            
            resDept.innerText = data.department;
            resDept.className = `badge badge-dept-${data.department.toLowerCase()}`;
            
            resCat.innerText = data.category;
            resCat.className = `badge`;
            
            resSev.innerText = data.severity;
            resSev.className = `badge badge-sev-${data.severity.toLowerCase()}`;
            
            // Reset textarea input
            complaintText.value = "";
            
            // Refresh dashboard figures
            refreshDashboard();
        } catch (error) {
            console.error("Error submitting complaint:", error);
        }
    }

    // API: Resolve Complaint
    async function resolveComplaint(id) {
        try {
            await fetch("/api/complaints/resolve", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ id })
            });
            refreshDashboard();
        } catch (error) {
            console.error("Error resolving complaint:", error);
        }
    }

    // API: Seed Mock Data
    async function handleSeedMockData() {
        if (!confirm("Are you sure you want to regenerate and seed 30 days of mock complaints? This will wipe the current DB records.")) {
            return;
        }
        
        try {
            btnSeed.innerText = "⚡ Seeding...";
            btnSeed.disabled = true;
            
            const response = await fetch("/api/generate-mock", { method: "POST" });
            const data = await response.json();
            
            if (data.status === "success") {
                refreshDashboard();
                classificationResult.style.display = "none";
            }
        } catch (error) {
            console.error("Error seeding mock data:", error);
        } finally {
            btnSeed.innerText = "⚡ Seed Mock Data";
            btnSeed.disabled = false;
        }
    }

    // Utility: HTML escaping
    function escapeHtml(unsafe) {
        return unsafe
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#039;");
    }

    window.updateHeatmapDetails = function(dept, cat, count, riskIndex) {
        const detailsBox = document.getElementById("heatmap-details");
        if (!detailsBox) return;
        if (count === 0) {
            detailsBox.innerHTML = `📊 <strong>${dept} - ${cat}</strong>: No active complaints recorded.`;
        } else {
            let riskText = "Low";
            let riskColor = "var(--color-low)";
            if (riskIndex >= 3.2) { riskText = "Critical"; riskColor = "var(--color-critical)"; }
            else if (riskIndex >= 2.5) { riskText = "High"; riskColor = "var(--color-high)"; }
            else if (riskIndex >= 1.7) { riskText = "Medium"; riskColor = "var(--color-medium)"; }
            
            detailsBox.innerHTML = `📊 <strong>${dept} - ${cat}</strong>: <strong>${count}</strong> complaints | Avg Severity Index: <span style="color: ${riskColor}; font-weight: bold;">${riskIndex}/4.0 (${riskText})</span>`;
        }
    };

    window.resetHeatmapDetails = function() {
        const detailsBox = document.getElementById("heatmap-details");
        if (detailsBox) {
            detailsBox.innerHTML = "💡 Hover over or click a cell to view systemic risk index details.";
        }
    };

    // Run
    init();
});
