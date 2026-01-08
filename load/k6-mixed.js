// k6-mixed.js: CRUD mix with expirations
import http from 'k6/http';
import { check, sleep } from 'k6';
import { Rate, Trend } from 'k6/metrics';

const API_BASE = __ENV.API_BASE || 'http://localhost:8085';

// Custom metrics
const crudErrors = new Rate('crud_errors');
const burnAfterReadSuccess = new Rate('burn_after_read_success');

export const options = {
  stages: [
    { duration: '30s', target: 5 },    // Ramp up slowly
    { duration: '3m', target: 20 },    // Maintain load
    { duration: '30s', target: 0 },    // Ramp down
  ],
  thresholds: {
    http_req_duration: ['p(95)<1000'], // 95% under 1s
    crud_errors: ['rate<0.15'],        // <15% errors (some expected due to expiry)
    checks: ['rate>0.85'],             // >85% checks pass
  },
};

// Track pastes for CRUD operations
let activePastes = [];

export default function() {
  const operation = Math.random();
  
  if (operation < 0.4) {
    // 40% CREATE operations
    createPaste();
  } else if (operation < 0.7) {
    // 30% READ operations
    readPaste();
  } else if (operation < 0.85) {
    // 15% UPDATE operations
    updatePaste();
  } else {
    // 15% DELETE operations
    deletePaste();
  }
  
  sleep(Math.random() * 2); // Variable sleep 0-2s
}

function createPaste() {
  const isBurnAfterRead = Math.random() < 0.1; // 10% burn-after-read
  const shortTtl = Math.random() < 0.2; // 20% short TTL for testing expiry
  
  const payload = {
    content: `Mixed test paste content ${Date.now()}`,
    ttl_sec: shortTtl ? Math.floor(Math.random() * 60) + 30 : Math.floor(Math.random() * 3600) + 300, // 30s-60s or 5m-1h
    burn_after_read: isBurnAfterRead,
    title: `Mixed Test ${Date.now()}`,
    syntax: ['plain', 'json', 'python', 'javascript'][Math.floor(Math.random() * 4)]
  };
  
  const response = http.post(`${API_BASE}/v1/pastes`, JSON.stringify(payload), {
    headers: { 'Content-Type': 'application/json' },
  });
  
  const success = check(response, {
    'create status is 201': (r) => r.status === 201,
    'create returns id': (r) => r.status === 201 && JSON.parse(r.body).id,
  });
  
  if (success) {
    const body = JSON.parse(response.body);
    activePastes.push({
      id: body.id,
      burnAfterRead: isBurnAfterRead,
      canUpdate: !isBurnAfterRead,
      expiresAt: body.expires_at
    });
    
    // Keep list manageable
    if (activePastes.length > 100) {
      activePastes = activePastes.slice(-50);
    }
  } else {
    crudErrors.add(1);
  }
}

function readPaste() {
  if (activePastes.length === 0) return;
  
  const paste = activePastes[Math.floor(Math.random() * activePastes.length)];
  const response = http.get(`${API_BASE}/v1/pastes/${paste.id}`);
  
  const success = check(response, {
    'read status is 200 or 404': (r) => r.status === 200 || r.status === 404,
  });
  
  if (response.status === 200) {
    const body = JSON.parse(response.body);
    
    // If it was burn-after-read, it should be gone now
    if (paste.burnAfterRead) {
      burnAfterReadSuccess.add(1);
      // Remove from active list
      const index = activePastes.findIndex(p => p.id === paste.id);
      if (index !== -1) {
        activePastes.splice(index, 1);
      }
    }
  } else if (response.status === 404) {
    // Expected for expired or burned pastes
    const index = activePastes.findIndex(p => p.id === paste.id);
    if (index !== -1) {
      activePastes.splice(index, 1);
    }
  } else {
    crudErrors.add(1);
  }
}

function updatePaste() {
  const updatablePastes = activePastes.filter(p => p.canUpdate);
  if (updatablePastes.length === 0) return;
  
  const paste = updatablePastes[Math.floor(Math.random() * updatablePastes.length)];
  
  const payload = {
    content: `Updated content ${Date.now()}`,
    ttl_sec: Math.floor(Math.random() * 1800) + 300, // 5m-30m
    title: `Updated ${Date.now()}`,
    syntax: 'json'
  };
  
  const response = http.put(`${API_BASE}/v1/pastes/${paste.id}`, JSON.stringify(payload), {
    headers: { 'Content-Type': 'application/json' },
  });
  
  const success = check(response, {
    'update status is 200 or 404': (r) => r.status === 200 || r.status === 404,
  });
  
  if (response.status === 404) {
    // Paste expired or was deleted
    const index = activePastes.findIndex(p => p.id === paste.id);
    if (index !== -1) {
      activePastes.splice(index, 1);
    }
  } else if (response.status !== 200) {
    crudErrors.add(1);
  }
}

function deletePaste() {
  if (activePastes.length === 0) return;
  
  const paste = activePastes[Math.floor(Math.random() * activePastes.length)];
  const response = http.del(`${API_BASE}/v1/pastes/${paste.id}`);
  
  const success = check(response, {
    'delete status is 204 or 404': (r) => r.status === 204 || r.status === 404,
  });
  
  // Remove from active list regardless
  const index = activePastes.findIndex(p => p.id === paste.id);
  if (index !== -1) {
    activePastes.splice(index, 1);
  }
  
  if (!success) {
    crudErrors.add(1);
  }
}

export function handleSummary(data) {
  const totalRequests = data.metrics.http_reqs?.values?.count || 0;
  const errorRate = data.metrics.crud_errors?.values?.rate || 0;
  const burnSuccessRate = data.metrics.burn_after_read_success?.values?.rate || 0;
  
  console.log(`\n=== Mixed CRUD Test Results ===`);
  console.log(`Total requests: ${totalRequests}`);
  console.log(`Error rate: ${(errorRate * 100).toFixed(2)}%`);
  console.log(`Burn-after-read success rate: ${(burnSuccessRate * 100).toFixed(2)}%`);
  console.log(`Active pastes at end: ${activePastes.length}`);
  
  return {
    'stdout': JSON.stringify(data, null, 2),
  };
}
