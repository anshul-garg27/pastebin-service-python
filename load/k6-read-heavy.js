// k6-read-heavy.js: 90% GET, 10% POST load test
import http from 'k6/http';
import { check, sleep } from 'k6';
import { Rate, Trend } from 'k6/metrics';

const API_BASE = __ENV.API_BASE || 'http://localhost:8085';

// Custom metrics
const createErrors = new Rate('create_errors');
const readErrors = new Rate('read_errors');
const cacheMisses = new Rate('cache_misses');

export const options = {
  stages: [
    { duration: '30s', target: 10 },   // Ramp up
    { duration: '2m', target: 50 },    // Stay at 50 VUs
    { duration: '30s', target: 0 },    // Ramp down
  ],
  thresholds: {
    http_req_duration: ['p(95)<500'], // 95% under 500ms
    create_errors: ['rate<0.1'],      // <10% create errors
    read_errors: ['rate<0.05'],       // <5% read errors
    checks: ['rate>0.95'],            // >95% checks pass
  },
};

// Store created paste IDs for reading
let pasteIds = [];

export function setup() {
  // Pre-create some pastes for reading
  console.log('Creating initial pastes...');
  const ids = [];
  
  for (let i = 0; i < 100; i++) {
    const payload = {
      content: `Initial paste content ${i}`,
      ttl_sec: 3600,
      title: `Test Paste ${i}`,
      syntax: 'plain'
    };
    
    const response = http.post(`${API_BASE}/v1/pastes`, JSON.stringify(payload), {
      headers: { 'Content-Type': 'application/json' },
    });
    
    if (response.status === 201) {
      const body = JSON.parse(response.body);
      ids.push(body.id);
    }
  }
  
  console.log(`Created ${ids.length} initial pastes`);
  return { pasteIds: ids };
}

export default function(data) {
  const { pasteIds } = data;
  
  // 90% reads, 10% creates
  if (Math.random() < 0.9) {
    // READ operation
    if (pasteIds.length > 0) {
      const randomId = pasteIds[Math.floor(Math.random() * pasteIds.length)];
      const response = http.get(`${API_BASE}/v1/pastes/${randomId}`);
      
      const success = check(response, {
        'read status is 200': (r) => r.status === 200,
        'read has content': (r) => r.status === 200 && JSON.parse(r.body).content,
      });
      
      if (!success) {
        readErrors.add(1);
      }
      
      // Check for cache hit/miss headers
      if (response.headers['X-Cache'] === 'miss') {
        cacheMisses.add(1);
      }
    }
  } else {
    // CREATE operation
    const payload = {
      content: `Load test paste content ${Date.now()}`,
      ttl_sec: 1800, // 30 minutes
      title: `Load Test Paste`,
      syntax: 'plain'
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
      pasteIds.push(body.id);
    } else {
      createErrors.add(1);
    }
  }
  
  sleep(0.1); // 100ms between requests
}

export function teardown(data) {
  console.log('Load test completed');
  console.log(`Total paste IDs: ${data.pasteIds.length}`);
}
