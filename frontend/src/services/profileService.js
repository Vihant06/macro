import api from './api';
import { supabase } from './supabase';

const targetFields = 'calories, protein_g, carbs_g, fat_g';
const today = () => new Date().toISOString().slice(0, 10);

export function toGoals(row) {
  return row ? {
    dailyCalories: row.calories,
    proteinGrams: row.protein_g,
    carbsGrams: row.carbs_g,
    fatGrams: row.fat_g,
  } : null;
}

export const profileService = {
  async getProfile() {
    const { data } = await api.get('/profile');
    return data.profile;
  },

  async save(profile) {
    const { data } = await api.put('/profile/settings', profile);
    return data;
  },

  async getGoals() {
    const { data, error } = await supabase.from('nutrition_targets').select(targetFields)
      .lte('target_date', today()).order('target_date', { ascending: false }).limit(1).maybeSingle();
    if (error) throw error;
    return toGoals(data);
  },

  async updateGoals(userId, goals) {
    const { data, error } = await supabase.from('nutrition_targets').upsert({
      user_id: userId, target_date: today(), calories: goals.dailyCalories,
      protein_g: goals.proteinGrams, carbs_g: goals.carbsGrams, fat_g: goals.fatGrams,
      bmr_calories: null, maintenance_calories: null, goal: null,
    }, { onConflict: 'user_id,target_date' }).select(targetFields).single();
    if (error) throw error;
    return toGoals(data);
  },
};
