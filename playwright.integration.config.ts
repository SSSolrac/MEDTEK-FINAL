import {defineConfig} from '@playwright/test';
export default defineConfig({testDir:'./integration-tests',timeout:120000,expect:{timeout:45000},workers:1,use:{baseURL:'http://127.0.0.1:5195',channel:'chrome',viewport:{width:1440,height:1000},trace:'retain-on-failure'},reporter:[['list'],['json',{outputFile:'../evidence/INTEGRATED_BROWSER_RESULTS.json'}]],outputDir:'../evidence/browser-traces'});
