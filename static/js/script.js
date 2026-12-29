async function toggleLight(room, btnElement) {
    try {
        const response = await fetch('/api/control_lights', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ room: room })
        });
        const data = await response.json();
        
        if(data.success) {
            // Smoothly animate the toggle switch WITHOUT reloading the page
            btnElement.classList.toggle('bg-blue-600');
            btnElement.classList.toggle('bg-gray-700');
            
            let knob = btnElement.querySelector('div');
            knob.classList.toggle('translate-x-5');
            knob.classList.toggle('bg-white');
            knob.classList.toggle('bg-gray-400');
        }
    } catch (err) { 
        console.error("Failed to toggle light:", err); 
    }
}

async function registerFace() {
    const nameInput = document.getElementById('memberName');
    const roleInput = document.getElementById('memberRole');
    const statusMsg = document.getElementById('regStatus');
    
    if(!nameInput.value.trim()) { alert("Please enter a name!"); return; }

    statusMsg.classList.remove('hidden', 'text-red-400', 'text-green-400');
    statusMsg.classList.add('text-yellow-400');
    statusMsg.innerText = "Analyzing facial vectors... Look directly at the camera.";

    try {
        const response = await fetch('/api/register', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name: nameInput.value, role: roleInput.value })
        });
        const data = await response.json();
        
        if(data.success) {
            statusMsg.classList.replace('text-yellow-400', 'text-green-400');
            statusMsg.innerText = data.message;
            if (data.message.includes("20/20") || data.message.includes("registered")) {
                setTimeout(() => location.reload(), 1500);
            }
        } else {
            statusMsg.classList.replace('text-yellow-400', 'text-red-400');
            statusMsg.innerText = data.message;
        }
    } catch (err) { statusMsg.innerText = "Network error occurred."; }
}

async function deleteMember(name) {
    if(!confirm(`Revoke access for ${name}?`)) return;
    try {
        const response = await fetch('/api/delete_member', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ name: name })
        });
        if((await response.json()).success) location.reload();
    } catch (err) { console.error(err); }
}

async function clearLogs() {
    if(!confirm('Wipe ALL system activity logs?')) return;
    try {
        const response = await fetch('/api/delete_activity', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' }
        });
        alert((await response.json()).message);
        location.reload();
    } catch (err) { console.error(err); }
}

async function trainModel() {
    try {
        const response = await fetch('/api/train', { method: 'POST' });
        alert((await response.json()).message);
    } catch (err) { console.error(err); }
}