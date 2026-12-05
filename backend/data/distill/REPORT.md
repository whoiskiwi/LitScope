# Distillation student — per-class report

X=3237 teacher papers, 1024-dim embeddings. Gate: support >= 12 AND CV-F1 >= 0.6.

| facet | class | support | precision | recall | F1 | trusted |
|---|---|--:|--:|--:|--:|:--:|
| is_topic | adoption_user_behavior | 378 | 0.59 | 0.64 | 0.61 | yes |
| is_topic | hci_human_ai | 228 | 0.60 | 0.54 | 0.57 | no |
| is_topic | strategy_governance_transformation | 819 | 0.72 | 0.80 | 0.76 | yes |
| is_topic | digital_work_knowledge | 382 | 0.61 | 0.68 | 0.65 | yes |
| is_topic | digital_innovation_entrepreneurship | 96 | 0.62 | 0.70 | 0.66 | yes |
| is_topic | platforms_ecommerce | 546 | 0.77 | 0.79 | 0.78 | yes |
| is_topic | ai_analytics_decision_support | 181 | 0.59 | 0.61 | 0.60 | no |
| is_topic | is_development_implementation | 366 | 0.53 | 0.75 | 0.62 | yes |
| is_topic | security_privacy | 173 | 0.92 | 0.84 | 0.88 | yes |
| is_topic | society_policy_sustainability | 180 | 0.58 | 0.61 | 0.59 | no |
| is_topic | is_theory_methods_discipline | 457 | 0.80 | 0.65 | 0.72 | yes |
| research_tradition | behavioral | 827 | 0.74 | 0.77 | 0.76 | yes |
| research_tradition | organizational | 808 | 0.71 | 0.76 | 0.73 | yes |
| research_tradition | economics | 468 | 0.69 | 0.79 | 0.74 | yes |
| research_tradition | design_science | 362 | 0.64 | 0.62 | 0.63 | yes |
| research_focus | behavior_cognition | 892 | 0.74 | 0.76 | 0.75 | yes |
| research_focus | interaction_collaboration | 208 | 0.65 | 0.68 | 0.67 | yes |
| research_focus | organization_process | 989 | 0.69 | 0.82 | 0.75 | yes |
| research_focus | economics_markets | 501 | 0.67 | 0.79 | 0.72 | yes |
| research_focus | technical_performance | 138 | 0.60 | 0.67 | 0.63 | yes |
| research_focus | design_implementation | 209 | 0.47 | 0.52 | 0.49 | no |
| research_focus | data_information_quality | 42 | 0.27 | 0.43 | 0.33 | no |
| research_focus | security_privacy | 91 | 0.67 | 0.63 | 0.65 | yes |
| research_focus | ethics_fairness | 65 | 0.59 | 0.60 | 0.60 | no |
| research_focus | policy_governance | 141 | 0.49 | 0.51 | 0.50 | no |
| research_focus | natural_mechanisms_materials | 1 | — | — | — | — |
| research_focus | health_biological_effects | 1 | — | — | — | — |
| research_focus | environment_resources | 7 | — | — | — | — |
| research_focus | social_cultural_historical | 96 | 0.41 | 0.47 | 0.44 | no |
| research_focus | formal_theory_proof | 119 | 0.55 | 0.66 | 0.60 | no |
| research_focus | observed_behavior | 129 | 0.27 | 0.39 | 0.32 | no |
| research_focus | cognition_perception | 280 | 0.41 | 0.59 | 0.48 | no |
| research_focus | organization_workflow | 8 | — | — | — | — |
| research_focus | task_technology_fit | 24 | 0.60 | 0.50 | 0.55 | no |
| research_focus | economic_value_market_impact | 65 | 0.37 | 0.54 | 0.44 | no |
| research_focus | system_quality_performance | 7 | — | — | — | — |
| research_focus | hci_interface_design | 48 | 0.30 | 0.52 | 0.38 | no |
| research_focus | social_impact_fairness | 5 | — | — | — | — |
| research_focus | governance_accountability | 1 | — | — | — | — |
| method.design | lab_experiment | 259 | 0.54 | 0.64 | 0.59 | no |
| method.design | field_experiment | 63 | 0.25 | 0.49 | 0.33 | no |
| method.design | natural_experiment | 50 | 0.34 | 0.34 | 0.34 | no |
| method.design | survey_study | 398 | 0.39 | 0.57 | 0.46 | no |
| method.design | observational_archival | 399 | 0.50 | 0.68 | 0.58 | no |
| method.design | case_study | 393 | 0.52 | 0.57 | 0.54 | no |
| method.design | qualitative_field_study | 177 | 0.23 | 0.40 | 0.29 | no |
| method.design | action_research | 34 | 0.64 | 0.41 | 0.50 | no |
| method.design | design_build_evaluate | 197 | 0.55 | 0.60 | 0.58 | no |
| method.design | analytical_model | 192 | 0.76 | 0.68 | 0.71 | yes |
| method.design | simulation | 57 | 0.36 | 0.25 | 0.29 | no |
| method.design | literature_review | 121 | 0.27 | 0.56 | 0.36 | no |
| method.design | conceptual | 463 | 0.46 | 0.62 | 0.53 | no |
| method.design | commentary | 100 | 0.64 | 0.67 | 0.66 | yes |
| method.data_source | questionnaire | 400 | 0.36 | 0.53 | 0.42 | no |
| method.data_source | experimental_measures | 280 | 0.55 | 0.64 | 0.59 | no |
| method.data_source | interviews | 145 | 0.14 | 0.30 | 0.19 | no |
| method.data_source | observation | 56 | 0.07 | 0.11 | 0.09 | no |
| method.data_source | digital_trace | 144 | 0.40 | 0.47 | 0.43 | no |
| method.data_source | user_generated_content | 69 | 0.43 | 0.46 | 0.45 | no |
| method.data_source | financial_market_data | 33 | 0.57 | 0.52 | 0.54 | no |
| method.data_source | documents_text | 216 | 0.42 | 0.30 | 0.35 | no |
| method.data_source | government_records | 17 | 0.29 | 0.41 | 0.34 | no |
| method.data_source | firm_records | 48 | 0.27 | 0.48 | 0.34 | no |
| method.data_source | secondary_survey | 8 | — | — | — | — |
| method.data_source | sensor_device | 1 | — | — | — | — |
| method.data_source | benchmark_dataset | 8 | — | — | — | — |
| method.data_source | simulated_data | 50 | 0.39 | 0.40 | 0.40 | no |
| method.data_source | no_empirical_data | 539 | 0.43 | 0.68 | 0.53 | no |
| method.analysis | sem_pls | 58 | 0.27 | 0.33 | 0.29 | no |
| method.analysis | regression | 165 | 0.22 | 0.43 | 0.29 | no |
| method.analysis | causal_identification | 46 | 0.16 | 0.35 | 0.22 | no |
| method.analysis | experimental_stats | 75 | 0.18 | 0.36 | 0.24 | no |
| method.analysis | qualitative_coding | 109 | 0.18 | 0.29 | 0.22 | no |
| method.analysis | content_analysis | 60 | 0.10 | 0.28 | 0.14 | no |
| method.analysis | machine_learning | 84 | 0.59 | 0.67 | 0.63 | yes |
| method.analysis | text_mining_nlp | 36 | 0.40 | 0.28 | 0.33 | no |
| method.analysis | network_analysis | 26 | 0.46 | 0.46 | 0.46 | no |
| method.analysis | optimization_derivation | 170 | 0.73 | 0.78 | 0.76 | yes |
| method.analysis | agent_based_simulation | 13 | 0.40 | 0.15 | 0.22 | no |
| method.analysis | meta_analytic | 11 | — | — | — | — |
| method.analysis | bibliometric | 19 | 0.73 | 0.58 | 0.65 | yes |
| evidence_type | self_reported | 494 | 0.43 | 0.61 | 0.51 | no |
| evidence_type | observed_records | 332 | 0.47 | 0.63 | 0.54 | no |
| evidence_type | experimental_measurement | 242 | 0.46 | 0.58 | 0.51 | no |
| evidence_type | financial_archival | 81 | 0.68 | 0.48 | 0.57 | no |
| evidence_type | text_evidence | 321 | 0.25 | 0.49 | 0.33 | no |
| evidence_type | interview_accounts | 172 | 0.21 | 0.35 | 0.26 | no |
| evidence_type | performance_benchmark | 116 | 0.65 | 0.64 | 0.65 | yes |
| evidence_type | simulation_output | 64 | 0.35 | 0.30 | 0.32 | no |
| evidence_type | formal_proof | 127 | 0.69 | 0.64 | 0.66 | yes |
| evidence_type | historical_sources | 12 | 1.00 | 0.17 | 0.29 | no |
| application_domain | healthcare | 168 | 0.91 | 0.93 | 0.92 | yes |
| application_domain | finance | 158 | 0.80 | 0.61 | 0.70 | yes |
| application_domain | education | 41 | 0.68 | 0.68 | 0.68 | yes |
| application_domain | government | 94 | 0.85 | 0.66 | 0.74 | yes |
| application_domain | retail | 231 | 0.80 | 0.71 | 0.76 | yes |
| application_domain | manufacturing | 73 | 0.59 | 0.62 | 0.60 | yes |
| manipulation | yes | 297 | 0.55 | 0.62 | 0.59 | no |

## Per-facet summary (trusted classes / total, mean CV-F1 of trusted)

| facet | trusted/total | mean F1 (trusted) |
|---|--:|--:|
| is_topic | 8/11 | 0.71 |
| research_tradition | 4/4 | 0.71 |
| research_focus | 6/24 | 0.70 |
| method.design | 2/14 | 0.69 |
| method.data_source | 0/15 | nan |
| method.analysis | 3/13 | 0.68 |
| evidence_type | 2/10 | 0.66 |
| application_domain | 6/6 | 0.73 |
| manipulation | 0/1 | nan |
