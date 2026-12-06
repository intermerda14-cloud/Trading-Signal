@echo off
cd /d %~dp0apps\windows
if not exist node_modules (
  npm install
)
npm run dev
