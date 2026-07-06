import { Operator } from '../../constant';
import CalculatorForm from '../calculator-form';
import ChartGeneratorForm from './chart-generator-form';
import InvokeForm from '../invoke-form';
import MinerUOCRForm from './mineru-ocr-form';
import WatermarkRemoverForm from '../watermark-remover-form';

export const ToolFormConfigMap = {
  [Operator.WatermarkRemover]: WatermarkRemoverForm,
  [Operator.Invoke]: InvokeForm,
  [Operator.MinerUOCR]: MinerUOCRForm,
  [Operator.Calculator]: CalculatorForm,
  [Operator.ChartGenerator]: ChartGeneratorForm,
};
