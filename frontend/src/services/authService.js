import { supabase } from './supabase';

export const authService = {
  async login(email, password) {
    const { error } = await supabase.auth.signInWithPassword({ email, password });
    if (error) throw error;
  },

  async signup(name, email, password) {
    const { data, error } = await supabase.auth.signUp({
      email,
      password,
      options: {
        data: { display_name: name },
        emailRedirectTo: window.location.origin,
      },
    });
    if (error) throw error;
    return data;
  },

  async loginWithGoogle() {
    const settings = await fetch(`${import.meta.env.VITE_SUPABASE_URL}/auth/v1/settings`, {
      headers: { apikey: import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY },
      signal: AbortSignal.timeout(8000),
    });
    if (!settings.ok) throw new Error('Could not reach sign-in. Please try again.');
    if (!(await settings.json()).external?.google) {
      throw new Error('Google sign-in is not set up for Macros yet. Use your email to sign in.');
    }
    const { data, error } = await supabase.auth.signInWithOAuth({
      provider: 'google',
      options: { redirectTo: window.location.origin, skipBrowserRedirect: true },
    });
    if (error) throw error;

    const address = new URL(data.url);
    const projectOrigin = new URL(import.meta.env.VITE_SUPABASE_URL).origin;
    if (address.protocol !== 'https:' || address.origin !== projectOrigin ||
        address.pathname !== '/auth/v1/authorize' ||
        address.searchParams.get('provider') !== 'google' ||
        address.searchParams.get('redirect_to') !== window.location.origin) {
      throw new Error('Macros could not verify the Google sign-in address. You can sign in with email.');
    }
    window.location.assign(address.href);
  },

  async logout() {
    const { error } = await supabase.auth.signOut({ scope: 'local' });
    if (error) throw error;
  },
};
