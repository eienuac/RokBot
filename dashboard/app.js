async function fetchStatus() {
    try {
        const response = await fetch('/api/status');
        const data = await response.json();
        renderDashboard(data);
    } catch (error) {
        console.error("Failed to fetch status:", error);
    }
}

function renderDashboard(data) {
    const container = document.getElementById('bots-container');
    
    // Convert object to array and separate system logs from bot ports
    const ports = Object.keys(data).filter(k => k !== 'system');
    const systemLogs = data['system'] ? data['system'].logs : [];

    if (ports.length === 0 && systemLogs.length === 0) {
        container.innerHTML = `<div class="col-span-full text-center py-10 text-slate-400">No active bots or logs. Start the bot from the GUI.</div>`;
        return;
    }

    let html = '';

    // Render individual bots
    ports.forEach(port => {
        const bot = data[port];
        const isRunning = bot.status === 'Çalışıyor' || bot.status === 'running';
        const statusColor = isRunning ? 'text-emerald-400' : 'text-rose-400';
        const borderGlow = isRunning ? 'shadow-[0_0_15px_rgba(52,211,153,0.1)]' : '';

        const logsHtml = bot.logs.map(log => {
            // Simple color coding for logs
            let color = 'text-slate-300';
            if (log.includes('HATA')) color = 'text-rose-400';
            if (log.includes('SİSTEM')) color = 'text-blue-400';
            if (log.includes('BAŞARILI')) color = 'text-emerald-400';
            if (log.includes('UYARI')) color = 'text-amber-400';
            return `<div class="mb-1 ${color}">${log}</div>`;
        }).join('');

        html += `
            <div class="glass-panel p-5 flex flex-col h-96 ${borderGlow} transition-all duration-300">
                <div class="flex justify-between items-start mb-4">
                    <div>
                        <h2 class="text-xl font-bold text-white">Port: ${port}</h2>
                        <div class="text-sm text-slate-400 mt-1 flex items-center">
                            <span class="inline-block w-2 h-2 rounded-full mr-2 ${isRunning ? 'bg-emerald-400' : 'bg-rose-400'}"></span>
                            <span class="${statusColor} font-medium">${bot.status || 'Unknown'}</span>
                        </div>
                    </div>
                    <div class="px-3 py-1 rounded-full bg-slate-800 border border-slate-700 text-xs font-semibold text-indigo-300">
                        ${bot.task || 'Idle'}
                    </div>
                </div>
                
                <div class="mt-2 mb-2 text-xs font-semibold text-slate-500 uppercase tracking-wider">Live Logs</div>
                
                <div class="bg-slate-900/50 rounded-lg p-3 flex-grow overflow-y-auto log-container font-mono text-xs whitespace-pre-wrap flex flex-col-reverse">
                    <div>${logsHtml || '<span class="text-slate-600">Waiting for logs...</span>'}</div>
                </div>
            </div>
        `;
    });

    // Render System Logs if available
    if (systemLogs.length > 0) {
        const sysLogsHtml = systemLogs.map(log => `<div class="mb-1 text-slate-300">${log}</div>`).join('');
        html += `
            <div class="glass-panel p-5 flex flex-col h-96 transition-all duration-300 col-span-1 md:col-span-2 xl:col-span-4">
                <div class="flex justify-between items-start mb-4">
                    <div>
                        <h2 class="text-xl font-bold text-white">System Logs</h2>
                        <div class="text-sm text-slate-400 mt-1 flex items-center">
                            <span class="inline-block w-2 h-2 rounded-full mr-2 bg-blue-400"></span>
                            <span class="text-blue-400 font-medium">Core Engine</span>
                        </div>
                    </div>
                </div>
                
                <div class="bg-slate-900/50 rounded-lg p-3 flex-grow overflow-y-auto log-container font-mono text-xs whitespace-pre-wrap flex flex-col-reverse">
                    <div>${sysLogsHtml}</div>
                </div>
            </div>
        `;
    }

    container.innerHTML = html;
}

// Fetch every 2 seconds
setInterval(fetchStatus, 2000);
fetchStatus();
