import { createRoot } from 'react-dom/client';
import { flushSync } from 'react-dom';
import { App } from './App';
import { startScene } from './scene/scene';
import './styles.css';

// React renders the page markup once; the three.js scene then takes it over (it looks its parts up by id).
const root = createRoot(document.getElementById('root')!);
flushSync(() => root.render(<App />));
startScene();
