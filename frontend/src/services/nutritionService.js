import { supabase } from './supabase';

const fields = 'id, food_name, meal, servings, calories, protein_g, carbs_g, fat_g';
const nutrients = {
  calories: 'calories',
  protein: 'protein_g',
  carbs: 'carbs_g',
  fat: 'fat_g',
};
const defaultGoals = { calories: 2000, protein: 150, carbs: 225, fat: 65 };

const mapNutrients = (map) => Object.fromEntries(
  Object.entries(nutrients).map(([key, column]) => [key, map(key, column)]),
);

export async function getDailyMacros(date) {
  const [logs, target] = await Promise.all([
    supabase.from('food_logs').select(fields).eq('logged_date', date),
    supabase.from('nutrition_targets').select('calories, protein_g, carbs_g, fat_g')
      .lte('target_date', date).order('target_date', { ascending: false }).limit(1).maybeSingle(),
  ]);
  if (logs.error) throw logs.error;
  if (target.error) throw target.error;

  const goals = mapNutrients((key, column) => target.data?.[column] ?? defaultGoals[key]);
  const consumed = mapNutrients((key, column) => {
    const total = logs.data.reduce((sum, entry) => sum + Number(entry[column] ?? 0), 0);
    return Math.round(total * 100) / 100;
  });

  return {
    goals,
    consumed,
    remaining: mapNutrients(key => Math.round((goals[key] - consumed[key]) * 100) / 100),
    percentComplete: mapNutrients(key => goals[key] > 0 ? 100 * consumed[key] / goals[key] : 0),
  };
}

export const foodService = {
  async getEntries(date) {
    const { data, error } = await supabase.from('food_logs').select(fields)
      .eq('logged_date', date).order('id');
    if (error) throw error;
    return data.map(entry => ({
      id: entry.id,
      foodName: entry.food_name,
      mealType: entry.meal?.toLowerCase(),
      servingSize: entry.servings,
      ...mapNutrients((key, column) => entry[column]),
    }));
  },

  async createEntry(entry) {
    const { data: { user }, error: authError } = await supabase.auth.getUser();
    if (authError) throw authError;
    if (!user) throw new Error('Sign in to log food.');
    const { error } = await supabase.from('food_logs').insert({
      user_id: user.id,
      logged_date: entry.date.slice(0, 10),
      food_name: entry.foodName,
      meal: entry.mealType,
      servings: entry.servingSize,
      ...Object.fromEntries(Object.entries(nutrients).map(([key, column]) => [column, entry[key]])),
    });
    if (error) throw error;
  },

  async deleteEntry(id) {
    const { error } = await supabase.from('food_logs').delete().eq('id', id);
    if (error) throw error;
  },
};
