#!/usr/bin/env python3
"""
Qwen 0.5B Model Server for OpenSN AI Node
This script loads and serves the Qwen-0.5B model via HTTP API.
"""

import os
import json
from flask import Flask, request, jsonify
from transformers import AutoModelForCausalLM, AutoTokenizer
import torch

app = Flask(__name__)

# Global model and tokenizer
model = None
tokenizer = None
model_loaded = False

def load_model():
    """Load Qwen-0.5B model"""
    global model, tokenizer, model_loaded
    
    print("Loading Qwen-0.5B model...")
    model_name = "Qwen/Qwen2.5-0.5B-Instruct"
    
    try:
        tokenizer = AutoTokenizer.from_pretrained(
            model_name,
            trust_remote_code=True
        )
        model = AutoModelForCausalLM.from_pretrained(
            model_name,
            torch_dtype=torch.float32,  # CPU 使用 float32
            device_map="cpu",
            trust_remote_code=True
        )
        model_loaded = True
        print(f"Model {model_name} loaded successfully!")
    except Exception as e:
        print(f"Failed to load model: {e}")
        model_loaded = False

@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint"""
    return jsonify({
        "status": "healthy",
        "model_loaded": model_loaded,
        "node_id": os.environ.get("NODE_ID", "unknown")
    })

@app.route('/generate', methods=['POST'])
def generate():
    """Generate text from prompt"""
    global model, tokenizer, model_loaded
    
    if not model_loaded:
        return jsonify({"error": "Model not loaded"}), 503
    
    data = request.json
    prompt = data.get("prompt", "")
    max_length = data.get("max_length", 100)
    
    if not prompt:
        return jsonify({"error": "No prompt provided"}), 400
    
    try:
        # 使用 chat 格式
        messages = [
            {"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": prompt}
        ]
        
        text = tokenizer.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=True
        )
        
        model_inputs = tokenizer([text], return_tensors="pt")
        
        with torch.no_grad():
            generated_ids = model.generate(
                **model_inputs,
                max_new_tokens=max_length,
                do_sample=True,
                temperature=0.7,
                top_p=0.9
            )
        
        generated_ids = [
            output_ids[len(input_ids):] 
            for input_ids, output_ids in zip(model_inputs.input_ids, generated_ids)
        ]
        
        response = tokenizer.batch_decode(generated_ids, skip_special_tokens=True)[0]
        
        return jsonify({
            "response": response,
            "node_id": os.environ.get("NODE_ID", "unknown")
        })
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/chat', methods=['POST'])
def chat():
    """Chat endpoint with conversation history"""
    global model, tokenizer, model_loaded
    
    if not model_loaded:
        return jsonify({"error": "Model not loaded"}), 503
    
    data = request.json
    messages = data.get("messages", [])
    max_length = data.get("max_length", 200)
    
    if not messages:
        return jsonify({"error": "No messages provided"}), 400
    
    try:
        text = tokenizer.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=True
        )
        
        model_inputs = tokenizer([text], return_tensors="pt")
        
        with torch.no_grad():
            generated_ids = model.generate(
                **model_inputs,
                max_new_tokens=max_length,
                do_sample=True,
                temperature=0.7,
                top_p=0.9
            )
        
        generated_ids = [
            output_ids[len(input_ids):] 
            for input_ids, output_ids in zip(model_inputs.input_ids, generated_ids)
        ]
        
        response = tokenizer.batch_decode(generated_ids, skip_special_tokens=True)[0]
        
        return jsonify({
            "response": response,
            "node_id": os.environ.get("NODE_ID", "unknown")
        })
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == '__main__':
    print("=" * 50)
    print("OpenSN AI Node - Qwen 0.5B Server")
    print("=" * 50)
    
    # 加载模型
    load_model()
    
    # 启动服务器
    app.run(host='0.0.0.0', port=5000)
