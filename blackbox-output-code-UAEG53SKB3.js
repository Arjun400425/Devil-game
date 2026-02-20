let player = { x: 20, y: 300, vx: 0, vy: 0, onGround: false };
let door = { x: 430, y: 280 };
let spikes = [];
let gravity = 0.8;
let jumpPower = -13;
let speed = 5;
let level = 1;
let gameRunning = true;

const playerEl = document.getElementById('player');
const gameEl = document.getElementById('game');
const levelEl = document.getElementById('level');
const messageEl = document.getElementById('message');

const levels = [
    { spikes: [{ x: 200, y: 325 }, { x: 400, y: 325 }], door: { x: 430, y: 280 } },
    { spikes: [{ x: 150, y: 325 }, { x: 300, y: 325 }, { x: 350, y: 250 }], door: { x: 430, y: 200 } },
    { spikes: [{ x: 100, y: 325 }, { x: 200, y: 325 }, { x: 300, y: 325 }, { x: 350, y: 150 }], door: { x: 430, y: 100 } },
    { spikes: [{ x: 50, y: 325 }, { x: 150, y: 325 }, { x: 250, y: 325 }, { x: 350, y: 325 }, { x: 380, y: 200 }], door: { x: 430, y: 280 } }
];

function loadLevel(lvlNum) {
    if (lvlNum > levels.length) {
        showMessage("🎉 YOU WIN!", true);
        return;
    }
    level = lvlNum;
    levelEl.innerText = level;
    player = { x: 20, y: 300, vx: 0, vy: 0, onGround: false };
    const lvlData = levels[lvlNum - 1];
    spikes = lvlData.spikes;
    door = lvlData.door;
    document.querySelectorAll('.spike').forEach(s => s.remove());