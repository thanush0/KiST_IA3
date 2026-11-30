import { Route, Routes } from "react-router-dom";
import { AppLayout, PublicLayout, RequireAuth, RequireRole } from "./components/Layout";
import { AdminPage } from "./pages/AdminPage";
import { AuthPage } from "./pages/AuthPage";
import { CheckPage } from "./pages/CheckPage";
import { ChecksPage } from "./pages/ChecksPage";
import { MerchantPage } from "./pages/MerchantPage";
import { MerchantRegisterPage } from "./pages/MerchantRegisterPage";
import { CollegeRegisterPage } from "./pages/CollegeRegisterPage";
import { ShopPage } from "./pages/ShopPage";
import { ClaimPage } from "./pages/ClaimPage";
import { Dashboard } from "./pages/Dashboard";
import { IssuerPage } from "./pages/IssuerPage";
import { Landing } from "./pages/Landing";
import { NotFound } from "./pages/NotFound";
import { PresentPage } from "./pages/PresentPage";
import { ReceiptPage } from "./pages/ReceiptPage";
import { SettingsPage } from "./pages/SettingsPage";
import { VerifyEmailPage } from "./pages/VerifyEmailPage";
import { VerifierDetail } from "./pages/VerifierDetail";
import { VerifierPage } from "./pages/VerifierPage";
import { WalletPage } from "./pages/WalletPage";

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/login" element={<AuthPage mode="login" />} />
      <Route path="/register" element={<AuthPage mode="register" />} />
      <Route path="/register/merchant" element={<MerchantRegisterPage />} />
      <Route path="/register/college" element={<CollegeRegisterPage />} />
      <Route path="/claim" element={<ClaimPage />} />
      <Route path="/check/:id" element={<CheckPage />} />
      <Route path="/shop/:merchantId" element={<ShopPage />} />
      <Route path="/verify-email" element={<VerifyEmailPage />} />
      <Route path="/verify/:id" element={<PresentPage />} />
      <Route path="/receipt" element={<ReceiptPage />} />
      <Route path="/receipt/:code" element={<ReceiptPage />} />
      <Route
        path="/app"
        element={
          <RequireAuth>
            <AppLayout />
          </RequireAuth>
        }
      >
        <Route index element={<Dashboard />} />
        <Route
          path="wallet"
          element={
            <RequireRole roles={["student"]}>
              <WalletPage />
            </RequireRole>
          }
        />
        <Route
          path="issuer"
          element={
            <RequireRole roles={["college"]}>
              <IssuerPage />
            </RequireRole>
          }
        />
        <Route
          path="verifier"
          element={
            <RequireRole roles={["merchant"]}>
              <VerifierPage />
            </RequireRole>
          }
        />
        <Route
          path="verifier/:id"
          element={
            <RequireRole roles={["merchant"]}>
              <VerifierDetail />
            </RequireRole>
          }
        />
        <Route
          path="merchant"
          element={
            <RequireRole roles={["merchant"]}>
              <MerchantPage />
            </RequireRole>
          }
        />
        <Route
          path="checks"
          element={
            <RequireRole roles={["merchant"]}>
              <ChecksPage />
            </RequireRole>
          }
        />
        <Route
          path="admin"
          element={
            <RequireRole roles={["admin"]}>
              <AdminPage />
            </RequireRole>
          }
        />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="*" element={<NotFound />} />
      </Route>
      <Route
        path="*"
        element={
          <PublicLayout>
            <NotFound />
          </PublicLayout>
        }
      />
    </Routes>
  );
}
