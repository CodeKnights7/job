import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
export default defineConfig({plugins:[react()],root:'react',server:{host:'127.0.0.1',proxy:{'/api':'http://127.0.0.1:8000','/health':'http://127.0.0.1:8000'}},publicDir:'../public',build:{outDir:'../dist',emptyOutDir:true}});
