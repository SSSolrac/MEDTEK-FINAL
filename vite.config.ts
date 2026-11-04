import {defineConfig,loadEnv} from 'vite';
import react from '@vitejs/plugin-react';
export default defineConfig(({mode})=>{
 const env=loadEnv(mode,process.cwd(),'');
 const backend=env.MEDTEK_DEV_API_PROXY||'http://127.0.0.1:8000';
 return {plugins:[react()],envPrefix:['VITE_','ENABLE_'],server:{host:'127.0.0.1',proxy:{'/api':{target:backend,changeOrigin:false}}},preview:{host:'127.0.0.1',proxy:{'/api':{target:backend,changeOrigin:false}}},build:{rollupOptions:{output:{manualChunks:{charts:['recharts']}}}}};
});
