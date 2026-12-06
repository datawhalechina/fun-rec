"""
测试所有模型


这个脚本演示了所有推荐模型的5步训练和评估流程:

1. 加载配置
2. 加载数据
3. 准备特征
4. 训练模型
5. 评估模型
"""

import os
import sys
import argparse

import funrec
from funrec_core.unified_ranking import UNIFIED_RANKING_MODELS
from funrec.utils import build_results_table

def test_model(model_type):
    """使用统一的5步FunRec流程训练和评估单个模型。"""
        
    
    print(f"=== {model_type.upper()} 训练和评估模型 ===")
    print()
    
    try:
        # 1: 加载配置
        print("1: 加载配置...")
        config = funrec.load_config(model_type)

        # 2: 加载数据
        print("2: 加载数据...")
        train_data, test_data = funrec.load_data(config.data)
                
        # 3: 准备特征
        print("3: 准备特征...")
        feature_columns, processed_data = funrec.prepare_features(config.features, train_data, test_data)

        # 4: 训练模型
        print("4: 训练模型...")        
        models = funrec.train_model(config.training, feature_columns, processed_data)
        
        # 5: 评估模型
        print("5: 评估模型...")
        metrics = funrec.evaluate_model(models, processed_data, config.evaluation, feature_columns)

        print(f"\n✅ {model_type.upper()} 模型训练和评估完成!")
        return True, metrics
        
    except Exception as e:
        print(f"\n❌ {model_type.upper()} 模型训练和评估失败: {str(e)}")
        import traceback
        traceback.print_exc()
        return False, None


def main():
    """主函数，运行不同模型的测试。"""
    
    # Available models
    available_models = {
        'user_cf': 'User-based Collaborative Filtering',
        'item_cf': 'Item-based Collaborative Filtering', 
        'swing': 'Swing Score-based Collaborative Filtering',
        'dssm': 'Deep Structured Semantic Model',
        'fm': 'Factorization Machine for Ranking',
        'afm': 'Attentional Factorization Machine for Ranking',
        'nfm': 'Neural Factorization Machine for Ranking',
        'pnn': 'Product-based Neural Network for Ranking',
        'fibinet': 'Feature Importance and Bilinear feature Interaction Network',
        'deepfm': 'Deep Factorization Machine for Ranking',
        'dcn': 'Deep & Cross Network for Ranking',
        'xdeepfm': 'eXtreme Deep Factorization Machine for Ranking',
        'autoint': 'AutoInt: Automatic Feature Interaction Learning',
        'fm_recall': 'Factorization Machine for Recall',
        'funksvd': 'FunkSVD Matrix Factorization',
        'biassvd': 'BiasedSVD Matrix Factorization',
        'youtubednn': 'YouTube Deep Neural Network',
        'mind': 'Multi-Interest Network with Dynamic routing',
        'sdm': 'Sequential Deep Matching Model',
        'sasrec': 'Self-Attentive Sequential Recommendation',
        'hstu': 'Hierarchical Structured Transformer Unit',
        'wide_deep': 'Wide&Deep Model',
        'din': 'Deep Interest Network',
        'dien': 'Deep Interest Evolution Network',
        'dsin': 'Deep Session Interest Network',
        'star': 'Star Topology Adaptive Recommender (Multi-Domain Ranking)',
        'hmoe': 'Hierarchical Mixture-of-Experts (Multi-Domain Ranking)',
        'shared_bottom': 'Shared-Bottom Multi-Task Learning',
        'mmoe': 'Multi-gate Mixture-of-Experts',
        'ple': 'Progressive Layered Extraction',
        'esmm': 'Entire Space Multi-Task Model', 
        'pepnet': 'PEPNet: Parameter & Embedding Personalized Network (Ranking)', 
        'apg': 'APG: Attention Personalized Gating (Ranking)',
        'm2m': 'M2M: Multi-Scenario Multi-Task Meta Learning (Ranking)',
        'prm': 'PRM: Page-wise Reranking Model',
        'prs': 'PRS: Permutation-wise Re-ranking (PMatch+PRank)',
        'item2vec': 'Item2Vec Retrieval Model',
        'eges': 'EGES Retrieval Model',
        **UNIFIED_RANKING_MODELS,
    }
    
    parser = argparse.ArgumentParser(description='训练推荐模型')
    parser.add_argument('--model', type=str, nargs='+', required=True,
                       help='要训练的模型类型。可以指定一个或多个模型，或 "all" 训练所有模型。 '
                            '示例: --model fm dcn autoint, --model all')
    args = parser.parse_args()
    
    # 确定要测试的模型
    if 'all' in args.model:
        models_to_test = list(available_models.keys())        
        print(f"要测试的模型: {len(models_to_test)} 个")
    else:
        # 验证所有指定的模型是否存在
        invalid_models = [m for m in args.model if m not in available_models]
        if invalid_models:
            print(f"无效的模型: {', '.join(invalid_models)}")
            print(f"可用的模型: {', '.join(sorted(available_models.keys()))}")
            sys.exit(1)
        
        models_to_test = args.model
        if len(models_to_test) == 1:
            print(f"测试 {available_models[models_to_test[0]]}")
        else:
            print(f"测试 {len(models_to_test)} 个模型: {', '.join(models_to_test)}")
            print("选定的模型:")
            for model in models_to_test:
                print(f"   - {model}: {available_models[model]}")
    
    print()
    
    results = {}
    
    # 测试每个模型
    for model_type in models_to_test:
        success, metrics = test_model(model_type)
        results[model_type] = {
            'success': success,
            'metrics': metrics,
            'name': available_models[model_type]
        }
        
        if not success and 'all' in args.model:
            print(f"\nStopping tests due to failure in {available_models[model_type]}")
            break
        
        if len(models_to_test) > 1:
            print("\n" + "-" * 50 + "\n")
    
    # 打印多个模型的总结
    print("\n" + "=" * 80)
    print("最终测试总结")
    print("=" * 80)
    print(build_results_table(results))
    
    # 总体结果
    all_passed = all(result['success'] for result in results.values())
    print()
    if all_passed:
        print("所有模型都通过了! FunRec 流程工作正常。")
    else:
        print("某些模型失败了! 请检查上面的错误。")
        sys.exit(1)
    
    return True


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1) 