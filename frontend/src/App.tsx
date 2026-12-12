import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { AppProvider } from './state';
import { Layout } from './components/Layout';
import { Dashboard } from './pages/Dashboard';
import { EditorPage } from './pages/Editor';
import { ScannerPage } from './pages/Scanner';
import { FixerPage } from './pages/Fixer';
import { ConverterPage } from './pages/Converter';
import { PreviewPage } from './pages/Preview';
import { BuilderPage } from './pages/Builder';
import { HistoryPage } from './pages/History';
import { SettingsPage } from './pages/Settings';

export default function App() {
  return (
    <AppProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<Dashboard />} />
            <Route path="editor" element={<EditorPage />} />
            <Route path="scanner" element={<ScannerPage />} />
            <Route path="fixer" element={<FixerPage />} />
            <Route path="converter" element={<ConverterPage />} />
            <Route path="preview" element={<PreviewPage />} />
            <Route path="builder" element={<BuilderPage />} />
            <Route path="history" element={<HistoryPage />} />
            <Route path="settings" element={<SettingsPage />} />
            <Route path="*" element={<Dashboard />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AppProvider>
  );
}
