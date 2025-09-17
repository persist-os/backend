from .base import call_convex_api
from typing import Union, List, Optional

"""
Use Pydantic models in crystal_models.py, DO NOT REWRITE ARGS 

Add routes to @routes.py in the convex_toolkit folder and follow the readme/migration guide to understand
how to define the routes using the new method. 

Connect to three endpoints: 

// Single query endpoint that mirrors getCrystalData exactly
app.post("/api/crystal/query", async (c) => {
  const ctx = c.env;
  const requestBody = await c.req.json();
  
  try {
    const result = await ctx.runQuery(api.crystalQueries.getCrystalData, requestBody);
    return c.json({ success: true, data: result });
  } catch (error: any) {
    return c.json({ success: false, error: error.message }, 500);
  }
});

// Single mutation endpoint that mirrors mutateCrystalData exactly
app.post("/api/crystal/mutate", async (c) => {
  const ctx = c.env;
  const requestBody = await c.req.json();
  
  try {
    const result = await ctx.runMutation(api.crystalMutations.mutateCrystalData, requestBody);
    return c.json({ success: true, data: result });
  } catch (error: any) {
    return c.json({ success: false, error: error.message }, 500);
  }
});

// Persona data convenience endpoint
app.post("/api/crystal/persona", async (c) => {
  const ctx = c.env;
  const requestBody = await c.req.json();
  
  try {
    const result = await ctx.runQuery(api.crystalQueries.getPersonaData, requestBody);
    return c.json({ success: true, data: result });
  } catch (error: any) {
    return c.json({ success: false, error: error.message }, 500);
  }
});



"""