# C:\Users\rishi\Desktop\fitness\plan_generator.py

from flask import Blueprint, request, jsonify, session
from flask_cors import CORS
from pymongo import MongoClient
import google.generativeai as genai
import os
import json
import asyncio

plan_blueprint = Blueprint('plan', __name__)
CORS(plan_blueprint)

# MongoDB setup (must be the same as in app.py)
MONGO_URI = "mongodb://localhost:27017/"
client = MongoClient(MONGO_URI)
db = client.fitness_app
user_data_collection = db.user_data

# --- Gemini API Setup ---
# ❗ IMPORTANT: Replace "YOUR_API_KEY_HERE" with your actual Gemini API key.
genai.configure(api_key="AIzaSyCT612NqlH3A7Zd3SuCvYkvbgrQIlpzXfU")

def calculate_bmi(weight_kg, height_ft, height_in):
    height_m = (height_ft * 0.3048) + (height_in * 0.0254)
    if height_m == 0:
        return 0
    bmi = weight_kg / (height_m ** 2)
    return round(bmi, 2)

async def get_dynamic_plan(program_type, age, weight, height, fitness_level, dietary_preferences):
    """Generates a comprehensive fitness plan using the Gemini API."""
    
    model = genai.GenerativeModel('gemini-1.5-pro')

    prompt = f"""
    You are an expert fitness coach and nutritionist. Your task is to create a personalized, comprehensive, week-long fitness plan tailored to a user's specific needs.

    The plan should include three key sections: "Workout Plan," "Diet Plan," and "Sleep Schedule."

    **User Information:**
    - **Program Type:** {program_type}
    - **Age:** {age} years
    - **Weight:** {weight} kg
    - **Height:** {height['ft']} ft {height['in']} in
    - **Fitness Level:** {fitness_level}
    - **Dietary Preferences / Restrictions:** {dietary_preferences if dietary_preferences else 'None'}

    **Instructions for Generating the Plan:**

    1.  **Workout Plan:**
        -   Provide a plan for at least 3 days.
        -   For each day, include a "day" (e.g., "Day 1"), a "title" (e.g., "Full Body Strength"), a "duration" (e.g., "60 mins"), and a "description" of the session.
        -   List the "exercises" for each day. Each exercise must have a "name", number of "sets", number of "reps", and a brief "description" of the exercise's focus.
        -   Ensure the workout plan is appropriate for the user's `fitness_level`.

    2.  **Diet Plan:**
        -   Create a diet plan for one full day.
        -   Include at least three meals: "Breakfast", "Lunch", and "Dinner."
        -   For each meal, provide a "title" for the meal and "details" on what the meal consists of.
        -   **Crucially, the diet plan must strictly adhere to the user's `dietary_preferences`. If they are vegetarian, do not include meat. If they specify no peanuts, ensure the plan avoids them.**

    3.  **Sleep Schedule:**
        -   Provide a "recommended_hours" of sleep for recovery.
        -   Provide a "routine" to help the user achieve better sleep.

    **Output Format:**
    -   Return the entire response as a single, valid JSON object.
    -   The JSON object should have three keys: `workout_plan` (an array of day objects), `diet_plan` (an array of meal objects), and `sleep_schedule` (an object).
    -   Do not include any text, explanations, or markdown outside of the JSON object.

    **Example JSON Structure:**
    ```json
    {{
      "workout_plan": [
        {{
          "day": "Day 1",
          "title": "...",
          "duration": "...",
          "exercises": [
            {{"name": "...", "sets": "...", "reps": "...", "description": "..."}}
          ]
        }}
      ],
      "diet_plan": [
        {{"meal_time": "Breakfast", "title": "...", "details": "..."}}
      ],
      "sleep_schedule": {{
        "recommended_hours": "...",
        "routine": "..."
      }}
    }}
    ```
    """

    try:
        response = await model.generate_content_async(prompt)
        
        # New, more robust JSON parsing
        response_text = response.text.strip('```json').strip('```')
        plan_data = json.loads(response_text)
        
        return {"success": True, "plan": plan_data}

    except Exception as e:
        print("-------------------- ERROR LOG START --------------------")
        print(f"Error calling Gemini API: {e}")
        
        # Added this block to print the raw response for debugging
        try:
            print("Gemini API returned the following raw text:")
            print(response.text)
        except NameError:
            print("Gemini API call failed entirely, no response text received.")
        
        print("-------------------- ERROR LOG END --------------------")
        return {"success": False, "error": str(e)}

@plan_blueprint.route('/generate-plan', methods=['POST'])
async def generate_plan():
    data = request.json
    program_type = data.get('programType', 'general')
    age = int(data.get('age', 0))
    weight_kg = float(data.get('weight', 0))
    height_ft = int(data.get('height', {}).get('ft', 0))
    height_in = int(data.get('height', {}).get('in', 0))
    fitness_level = data.get('fitnessLevel', 'beginner')
    dietary_preferences = data.get('dietaryPreferences', '')

    bmi = calculate_bmi(weight_kg, height_ft, height_in)

    # Call the new dynamic plan generator
    plan_result = await get_dynamic_plan(
        program_type,
        age,
        weight_kg,
        {"ft": height_ft, "in": height_in},
        fitness_level,
        dietary_preferences
    )
    
    if not plan_result['success']:
        return jsonify({"success": False, "message": "Failed to generate plan."}), 500

    plan_data = plan_result['plan']

    # Store the generated plan and user data in MongoDB
    user_email = session.get('user_email')
    if user_email:
        user_data_collection.update_one(
            {"user_email": user_email},
            {"$set": {
                "program_type": program_type,
                "plan": plan_data,
                "stats": {
                    "age": age,
                    "weight": weight_kg,
                    "height_ft": height_ft,
                    "height_in": height_in,
                    "bmi": bmi,
                    "fitness_level": fitness_level
                }
            }},
            upsert=True
        )
    
    response_data = {
        "bmi": bmi,
        "workout_plan": plan_data.get('workout_plan', []),
        "diet_plan": plan_data.get('diet_plan', []),
        "sleep_schedule": plan_data.get('sleep_schedule', {})
    }
    
    return jsonify(response_data)